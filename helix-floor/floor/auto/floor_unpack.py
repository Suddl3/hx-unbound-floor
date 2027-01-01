"""A picture send's pieces go to the Floor packed: its RAM gets blocks of raw deflate data and unpacks them itself
(m4/floor_unpack.s). Nothing is installed: a restart takes the code away. What reaches the card is the same bytes as without it.

For a tool: start(p) once in a session, after floor_check.start(p); then floor_emmc.Writer loads its pieces with it
(p.unpacker). It is used only with the Floor's own check on: that shows the uploaded code as sent before it is run, and the
unpacked bytes of every piece right before the piece is written. A piece that is not right is sent again as it is, and
the unpacker is out of use for the session, with the reason in p.unpack_note. HX_FLOOR_PACK=0 leaves it out from the start.

The Floor runs code 3 to 6 times as fast from its on-chip RAM as from SDRAM. A build leaves some of that free
(fast_room.py); PLACES says where, for the builds whose code lies on both sides of the place. There the code goes too:
only over zeros, or where the very same code lies already (m4/floor_fast_look.s copies the place to SDRAM for the Floor's
check). Before every run the Floor compares it with the same bytes in SDRAM and runs nothing that differs (m4/floor_go.s). Then put() does a piece: its blocks go to three stages in turn, and requests of
floor_check's have them unpacked and the piece checked and written. Those go over the Floor's second editor port (0x03F1,
Door), so the Floor does that work while the next blocks arrive; without that port they go in turn over the one there is.
What one picture has in common with an earlier one the Floor copies itself (shared()).
Anything else at the place: it is another's, nothing is written there and the code in SDRAM does the work, with the reason in p.fast_note.
HX_FLOOR_FAST=0 leaves it out from the start, HX_FLOOR_DOORS=1 the second port.

  floor_unpack.py try      RAM only, nothing touches the card: the upload, then the same made-up pieces packed and as they are,
                           timed and compared. HX Edit must be closed.
"""
import collections
import concurrent.futures
import os
import random
import struct
import sys
import time
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import floor_check  # noqa: E402
import floor_emmc  # noqa: E402
import hx_ctl  # noqa: E402
import hx_link  # noqa: E402

AT = 0x29F0B000                         # free SDRAM: the code
STAGE, STAGE_END = 0x29F12000, 0x29F1C000                 # free SDRAM: one packed block, its head of 16 bytes first
MAGIC = b"HXFZ"
BLOCK = 0x10000                         # bytes unpacked a call: the editor's task is held that long
TAIL = 32                               # floor_poke.write_bulk sends a last chunk below this byte by byte
# m4/floor_unpack.s assembled (tests/test_floor_unpack.py compares)
CODE = bytes.fromhex(
    "dff88c042de9f84fe846aff20c0b074657f8040bdff87c14884240f0bc800ecf49f6f070814200f2b680dff86c048242c0f0b180dff8"
    "6404801ac0f0ac80834200f2a98038460144164613440024002500f04af904f0010c48ea0c08c4f3410ce408033d00f19780bcf1010f"
    "c0f0998000f0b180bcf1020f40f08d8046e19a4280f0898002f8017b102d0ed20f1a0cd0012f05d030f8027baf403c43103504e010f8"
    "017baf403c4308350bf59f6edef800c094faa4f77f0ce6443ef804cb6745fbd23ef9029caeeb0b0eaef2fc4e4fea9e0ecef10f0c37fa"
    "0cf74f4424fa0ef4b5eb0e050bf23c5e3ef8177053d4b7f5807fc4d346d0a7f201171c2f4bd80cbfff274ff0020c01d000f0cbf807f1"
    "030a00f093f81e2f3ed25ff0010c00f0c1f807f10109a2eb060ce14534d8a3eb020ce24530d8a2eb090cb9f1020f0ad0b9f1040f15d3"
    "baf1040a0ed35cf8047b42f8047bf7e7bcf8007047ea0747baf1040a02d342f8047bf9e70af1040aa2eb090cbaf1000f88d01cf8017b"
    "02f8017baaf1010af5e75feac87c3ff462af9a4202d10120bde8f88f28f00108c5460020bde8f88fed08401b002400250f1a042ff2d3"
    "30f8027b0230b1eb00094f45ebd8b3eb02094f45e7d8002fdcd010f801cb02f801cb013ff7e7dff8c8c200275ff00809902f28bf4ff0"
    "0909b7f5807f28bf4ff00709b7f58c7f28bf4ff00809b7f5907f28bf4ff005090cf807900137b7f5a07fe4d340f220195ff0200a0fb4"
    "a04849460bf59f6200f0e5f89d48484451460bf27c7200f0def80fbc26e700b5102d0ed20f1a0cd0012f05d030f8027baf403c431035"
    "04e010f8017baf403c4308350bf27c7edef800c094faa4f77f0ce6443ef804cb6745fbd23ef9029caeeb0b0eaef5f06e4fea9e0ecef1"
    "0f0c37fa0cf74f4424fa0ef4b5eb0e050bf5f86e3ef8177000bd27fa0cf9b9f1020f38bf704700b54ff0010e0efa0cfeaef1010c07ea"
    "0c0747ea0e07a9f1010907fa09fc00f00cf8012717fa09f7013f274047ea0c0724fa09f4b5eb090500bd102d0ed20f1a0cd0012f05d0"
    "30f8027baf403c43103504e010f8017baf403c4308357047fff7ecff4eb4c4f3441a0af1010ac4f30406564406f20116c4f3832909f1"
    "0409a40b0e3d3ff531af5a4a0023c2e90033c2e902331361fff7d1ff04f00707e408033d3ff522af0ff2501c1cf803c002f80c700133"
    "4b45eed303b4104613210bf27c7200f040f803bc4a4a0023fff75fff102f02d2d75401332fe0b946fff7aeff0027b9f1110f09d315d8"
    "bc4604f007070337e408033d3ff5f8ae14e05f1e3ff5f4ae12f807c004f003070337a408023d3ff5ebae07e0bc46c4f306070b37e409"
    "073d3ff5e2ae03eb0709b1453ff6ddae02f803c00133013ffad1b342c6d3a6eb0a094ebc13e72de9f04289b0002300244df804300434"
    "202cfad10024055d3df8156001362df8156001348c42f6d300230024012514605b003df815601eb117680fb9af0017602df81540e71a"
    "02eb8509a9f80270a4199b19c5f10f0703fa07f7b7f5004f3ff6a1aea9f800700135102de1d16ff48037176417680fb9402717604432"
    "0024055d35b13df8156022f8164001362df8156001348c42f3d309b0bde8f08200bf0020f1294858465a0000f2290000f62900baf029"
    "10111200080709060a050b040c030d020e010f002de9f04300200023dff83090c846103a11d3f0c9e4fb083008fb09f8e5fb083008fb"
    "09f8e6fb083008fb09f8e7fb083008fb09f8ebe75840bde8f083f5775f91")
# m4/floor_go.s and m4/floor_fast_look.s assembled (tests/test_floor_fast.py compares)
GO = bytes.fromhex(
    "042301e040f2b8432de9f0410b4c0a4d1b1943f0010c40f23e1654f8047b55f8048b474504d1013ef7d1bde8f04160470020bde8f081"
    "00bf00b0f02900000000")
LOOK = bytes.fromhex("0649054a40f2002351f8040b42f8040b013bf9d1002070470020f12900000000")
GO_AT = AT + 0x800
LEAST, WORTH = 16, 1000        # shared(): so many sectors at least, and what packs to so many bytes
STAGES = (STAGE, 0x29FA8000, 0x29FB2000)                  # free SDRAM, each as long as the first (m4/floor_check.s has them too)
LOOK_AT = AT + 0x900                    # free SDRAM
SUM_AT, FAST_SIZE = 0x4B8, 0x800        # in CODE; the fast place: CODE, then its tables, new with every block
STEP = 0x915F77F5
# The builds whose free place is known, as `fast_room.py IMAGE.hxf` prints it: the place, and the code before and after the
# free run by address and CRC-32. SPMNLV has none here: what may use its zeros at run time is not known
SIDE = 0x100
assert GO_AT == AT + FAST_SIZE
PLACES = ((0x1001BC30, (0x1001B3C4, 0x771E2FD6), (0x1001C438, 0xB52AA1BD)),)     # SMNLFIV


def factors():
    out, x = [], 1
    for _ in range(floor_emmc.MAX * 128):
        x = x * STEP & 0xFFFFFFFF
        out.append(x)
    return np.array(out, np.uint64)


FACTORS = factors()


def total(data):
    """The sum of a piece (a multiple of 16 bytes) as m4/floor_unpack.s `sum` has it."""
    words = np.frombuffer(data, "<u4").astype(np.uint64)
    x = int((words * FACTORS[:len(words)]).sum(dtype=np.uint64))        # (64 bits, what is above them falls away)
    return (x >> 32 ^ x) & 0xFFFFFFFF


def packed(data, addr, level=6):
    """The block that unpacks to data at addr, or None: it does not fit, or gains too little."""
    z = zlib.compressobj(level, zlib.DEFLATED, -15, 9)
    body = z.compress(data) + z.flush()
    if len(body) + 16 > min(STAGE_END - STAGE - TAIL, len(data) * 7 // 8):
        return None
    out = MAGIC + struct.pack("<3I", len(body), addr, len(data)) + body
    last = len(out) % floor_emmc.floor_poke.BULK_CHUNK
    return out + bytes(TAIL - last if 0 < last < TAIL else 0)


def blocks(data, addr):
    """The blocks that unpack to data at addr, each as short as a stage: what does not gain is stored, in halves."""
    out = []
    for off in range(0, len(data), BLOCK):
        part = data[off:off + BLOCK]
        whole = packed(part, addr + off, 9)
        for k in range(0, len(part), BLOCK // 2) if whole is None else ():
            half = part[k:k + BLOCK // 2]
            z = zlib.compressobj(0, zlib.DEFLATED, -15)
            body = z.compress(half) + z.flush()
            out.append(packed(half, addr + off + k, 9) or MAGIC + struct.pack("<3I", len(body), addr + off + k, len(half)) + body)
            assert len(out[-1]) <= STAGE_END - STAGE
        if whole:
            out.append(whole)
    return out


def shared(pieces):
    """What the (sector, data) have in common with the ones before them (one picture may be several blocks' or captures'):
    per piece [(place in it, sectors, from where)] with from where as floor_check's COPY has it, on the card or in the piece."""
    out, first, at = [], {}, {}
    for sector, data in pieces:
        rows = [data[k:k + 512] for k in range(0, len(data), 512)]
        found, k = [], 0
        while k < len(rows):
            src, n = first.get(rows[k]), 0
            while src is not None and k + n < len(rows) and at.get(src + n) == rows[k + n] and not sector + k <= src + n < sector + len(rows):
                n += 1
            if n >= LEAST and len(zlib.compress(data[512 * k:512 * (k + n)], 1)) > WORTH:
                found.append((k, n, src - sector if sector <= src < sector + len(rows) else src))
                k += n
                continue
            first.setdefault(rows[k], sector + k)
            at[sector + k] = rows[k]
            k += 1
        for k, n, _ in found:
            at.update(zip(range(sector + k, sector + k + n), rows[k:k + n]))
        out.append(found)
    return out


def steps(data, common=()):
    """The blocks and the COPY requests' words that make a piece in BUF, in order."""
    out, k = [], 0
    for at, n, src in [*common, (len(data) // 512, 0, 0)]:
        out += blocks(data[512 * k:512 * at], floor_emmc.BUF + 512 * k)
        if n:
            out.append((src, n, at))
        k = at + n
    return out


class Door:
    """floor_check's requests over the Floor's second editor port, one at a time: the first port is free for blocks meanwhile.
    None other uses the port now: the link bridge has it only while HX Edit holds the first."""

    def __init__(self, p):
        self.p = p
        self.channel = hx_ctl.Channel(p.ctl.link, hx_link.BRIDGE_HOST, hx_link.BRIDGE_PORT, hx_link.BRIDGE_SVC, timeout=5.0, bridge=True)
        self.channel.busy = True

    def send(self, kind, *words):
        ch, check = self.channel, self.p.checker
        check.busy, self.kind = True, kind
        ch.seq = (ch.seq + 1) & 0xFFFF
        ch.send(floor_check.CMD, check.packet(kind, *words))

    def ready(self):
        return len(self.channel.st.rxbuf) >= 8

    def result(self):
        try:
            got = self.channel.answer(floor_check.CMD, floor_check.TIMEOUT)
        except hx_ctl.HxError as error:
            raise floor_check.Odd(str(error)) from error
        finally:
            self.p.checker.busy = False
        return self.p.checker.answer(self.kind, got)[0]

    def close(self):
        self.channel.close()


class OneDoor:
    """The same without a second port: the request goes when its result is asked for."""

    def __init__(self, p):
        self.p = p

    def send(self, *request):
        self.asked = request

    def ready(self):
        return True

    def result(self):
        return self.p.checker.request(*self.asked)[0]

    def close(self):
        pass


class Unpacker:
    def __init__(self, p):
        self.p, self.fast, self.crc, self.door = p, None, None, None
        self.free, self.jobs, self.running = list(STAGES), collections.deque(), None
        self.flying = []                # the pieces put() took and that are not known to be written: (sector, data, landed)
        self.packing, self.pool = {}, None
        self.on_card = set()            # the sectors put() was given: a later piece may copy from them, as requests go in order

    def seen(self, addr, n=FAST_SIZE):
        """The CRC-32 of n <= FAST_SIZE bytes at addr, on-chip RAM."""
        ask, look = self.p.checker.ask, LOOK[:-4] + struct.pack("<I", addr)
        if ask(LOOK_AT, len(look), 0)[0] != zlib.crc32(look):
            self.p.write_bulk(LOOK_AT, look)
            if ask(LOOK_AT, len(look), 0)[0] != zlib.crc32(look):
                raise floor_check.Odd("the code that looks at it is not as sent")
        self.p.write_bulk(STAGE, b"\xA5" * TAIL)         # (so that a look that did not run shows)
        self.p.call(LOOK_AT)
        return ask(STAGE, n, 0)[0]

    def start_fast(self):
        """The code in on-chip RAM too, where this build leaves some free (or that holds it already)."""
        try:
            addr = next((at for at, *sides in PLACES if all(self.seen(side, SIDE) == crc for side, crc in sides)), None)
            if addr is None:
                raise floor_check.Odd("no free place is known for this build")
            there = self.seen(addr)
            if there == zlib.crc32(bytes(FAST_SIZE)):
                self.p.write_bulk(addr, CODE)
                if self.seen(addr, len(CODE)) != zlib.crc32(CODE):
                    raise floor_check.Odd("its code is not as sent")
            elif self.seen(addr, len(CODE)) != zlib.crc32(CODE):
                raise floor_check.Odd("its place is not free")
            go = GO[:-4] + struct.pack("<I", addr)
            self.p.write_bulk(GO_AT, go)
            if self.p.checker.ask(GO_AT, len(go), 0)[0] != zlib.crc32(go):
                raise floor_check.Odd("the way into it is not as sent")
        except (floor_check.Odd, AttributeError) as error:
            self.p.fast_note = str(error)
            return
        self.fast, self.crc, self.way, self.p.fast_note = addr, zlib.crc32(CODE + go), zlib.crc32(go), None
        self.door = OneDoor(self.p)
        if getattr(self.p.ctl, "link_kind", None) == "usb" and os.environ.get("HX_FLOOR_DOORS") != "1":
            try:
                self.door = Door(self.p)
            except hx_link.NoBridgePort:                # (a firmware without it)
                pass
        self.p.ctl.ed.busy = True

    def ahead(self, pieces):
        """The (sector, data) that put() will get: packed meanwhile."""
        if self.fast and self.pool is None:
            self.pool = concurrent.futures.ThreadPoolExecutor(min(8, os.cpu_count() or 1))
        if self.fast:
            self.packing.update({s: (d, c, self.pool.submit(steps, d, c)) for (s, d), c in zip(pieces, shared(pieces))})

    def put(self, sector, data, landed):
        """data to the card at sector, by the fast code; landed() once it is known to be written (perhaps in a later call).
        -> [] or, when something was not as sent, what is to be written another way: every piece not known to be written, as
        (sector, data, landed), and the fast code is out of use. An error of a write itself stops the tool."""
        had, common, coming = self.packing.pop(sector, (None, (), None))
        ready = had == data and all(src < 512 or self.on_card.issuperset(range(src, src + n)) for _, n, src in common)
        self.on_card.update(range(sector, sector + len(data) // 512))
        self.flying.append((sector, data, landed))
        try:
            for block in coming.result() if ready else steps(data):
                if type(block) is tuple:
                    self.job(None, floor_check.COPY, *block)
                    continue
                while not self.free:
                    self.turn(True)
                stage = self.free.pop(0)
                self.p.place(stage, block, between=self.turn)
                self.job(stage, floor_check.UNPACK, stage, self.way, 0)
            self.job(None, floor_check.WRITE, sector, len(data) // 512, total(data))
        except floor_check.Odd as error:
            return self.gave_up(error)
        return []

    def finish(self):
        """Wait until all of it is written. -> as put()."""
        try:
            while self.running:
                self.turn(True)
        except floor_check.Odd as error:
            return self.gave_up(error)
        return []

    def gave_up(self, error):
        self.p.ctl.ed.busy = False
        left, self.flying, self.fast, self.p.fast_note = self.flying, [], None, str(error)
        self.jobs.clear()                               # (none runs: it was a result that said so)
        self.running = None
        return left

    def job(self, stage, *request):
        self.jobs.append((stage, *request, self.crc))
        self.turn()

    def turn(self, wait=False):
        """The result of the request under way, if it is there (or wait for it), and the next one goes."""
        if self.running and (wait or self.door.ready()):
            stage, kind, *words = self.running
            said = self.door.result()
            self.running = None
            if said != floor_check.DONE:
                if kind == floor_check.WRITE and said >> 31:
                    raise SystemExit(f"write {words[0]:#x} x {words[1]}: error {said - (1 << 32)}")
                raise floor_check.Odd({floor_check.DIFFERS: "a piece was not as sent",
                                       floor_check.NO_UNPACKER: "its code is not as sent"}.get(said, f"an answer of {said}"))
            if stage:
                self.free.append(stage)
            if kind == floor_check.WRITE:
                self.flying.pop(0)[2]()
        if self.jobs and not self.running:
            self.running = self.jobs.popleft()
            self.door.send(*self.running[1:])

    def close(self):
        self.p.ctl.ed.busy = False
        if self.door:
            self.door.close()
        if self.pool:
            self.pool.shutdown(cancel_futures=True)

    def load(self, addr, data):
        """data to addr, in blocks. False: nothing of it was sent. True: the Floor should hold it; holds() says whether it does."""
        if self.holds(AT, CODE) is None:                # (every time, before a byte of it is run)
            return False
        for off in range(0, len(data), BLOCK):
            part = data[off:off + BLOCK]
            block = packed(part, addr + off)
            self.p.place(addr + off if block is None else STAGE, block or part, AT if block else 0)
        return True

    def holds(self, addr, data):
        """What floor_check's look gives when the Floor holds data at addr. None: it does not, or did not say; this unpacker
        is out of use then, the check is not (it was the data that was not as sent)."""
        try:
            crc, slots = 0, None
            for off in range(0, len(data), floor_check.CHUNK):
                crc, slots = self.p.checker.ask(addr + off, min(floor_check.CHUNK, len(data) - off), crc)
            if crc == zlib.crc32(data):
                return slots
            why = "its code is not as sent" if addr == AT else "a piece did not unpack as sent"
        except (floor_check.Odd, AttributeError) as error:                  # (the check went out of use meanwhile)
            why = str(error)
        drop(self.p, why)
        return None


def drop(p, why):
    p.unpacker, p.unpack_note = None, why


def start(p):
    """Put the code on the Floor and use it for the rest of p's session, if it can be. -> whether it is."""
    p.unpacker, p.unpack_note, p.fast_note = None, "HX_FLOOR_PACK=0", "HX_FLOOR_FAST=0"
    if os.environ.get("HX_FLOOR_PACK") == "0":
        return False
    if getattr(p, "checker", None) is None:
        p.unpack_note = "the Floor's own check is not on"
        return False
    new = Unpacker(p)
    p.write_bulk(AT, CODE)
    if new.holds(AT, CODE) is None:
        return False
    p.unpacker, p.unpack_note = new, None
    if os.environ.get("HX_FLOOR_FAST") != "0":
        new.start_fast()
    return True


def made_up(kind, n):
    """n bytes like a picture's (half of it one see-through pixel, the rest pixels near each other) or a background's."""
    r, out = random.Random(1), bytearray()
    while len(out) < n:
        if kind == "picture" and r.random() < 0.5:
            out += b"\0\x80" * r.randrange(20, 200)
        else:
            x = r.randrange(0x7000)
            out += b"".join(struct.pack("<H", x + r.choice((0, 0, 0, 1, 33))) for _ in range(r.randrange(10, 60)))
    return bytes(out[:n])


def main():
    import floor_poke
    if sys.argv[1:] != ["try"]:
        sys.exit(__doc__)
    with floor_poke.Poke() as p:
        p.enable_bulk()
        if not floor_check.start(p) or not start(p):
            sys.exit(p.check_note or p.unpack_note)
        print("on the Floor, and it is as sent; " + (f"in on-chip RAM at {p.unpacker.fast:#x}" if p.unpacker.fast
                                                     else f"in SDRAM only ({p.fast_note})"), flush=True)
        size = floor_emmc.MAX * 512
        for kind in ("picture", "background"):
            data = made_up(kind, size)
            part = packed(data[:BLOCK], floor_emmc.BUF)
            p.write_bulk(STAGE, part)
            t = time.perf_counter()
            p.call(AT)
            print(f"{kind}: {BLOCK} bytes unpacked from {len(part)}, with the call: {1000 * (time.perf_counter() - t):.1f} ms", flush=True)
            t = time.perf_counter()
            fine = p.unpacker.load(floor_emmc.BUF, data)
            took = time.perf_counter() - t
            print(f"{kind}: a piece of {size} bytes packed: {took:.2f} s, "
                  + ("right" if fine and p.unpacker.holds(floor_emmc.BUF, data) else f"WRONG ({p.unpack_note})"), flush=True)
            if p.unpacker is None:
                sys.exit(1)
            t = time.perf_counter()
            p.write_bulk(floor_emmc.BUF, data)
            print(f"{kind}: the same as it is: {time.perf_counter() - t:.2f} s", flush=True)


if __name__ == "__main__":
    main()
