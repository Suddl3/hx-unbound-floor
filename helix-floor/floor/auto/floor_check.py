"""The Floor checks what arrived itself: editor command 0x1d, uploaded to its RAM (m4/floor_check.s), answers with the CRC-32 of
a range and the bytes of floor_emmc.py's stubs and result words. A peek window that shows the same is 768,000 bytes, 1.84 s.
Nothing is installed: a restart takes the command away.

  floor_check.py look      nothing is written or run: whether the Floor's stock code and command table are as this needs them
  floor_check.py put       RAM only: the module is uploaded and compared, and not run
  floor_check.py try       RAM only, nothing touches the card: the upload, the command, ranges of 0 bytes to 256 KB, timed and
                           compared with a window, and a range it must refuse. HX Edit must be closed.
  floor_check.py read      after `try` was fine: 512 sectors of the card read (only read), compared with a window

For a tool: start(p) once in a session, then floor_emmc.Writer and same() use it (p.checker). Whatever does not go as it
should (a firmware it does not know, the command not there, an answer that is not one) takes it out of use for the session,
with the reason in p.check_note, and the windows do the work as without it. HX_FLOOR_CHECK=0 leaves it out from the start.

What is run and believed:
  - No byte of the module is run before a window has shown all of it as sent, in every session, whatever an earlier one
    left there. Then fc_arm looks at the stock code the command uses and at the command's place in the table, and gives
    its verdict in RAM; a second window reads that before the first request goes out.
  - The table's place is zero after a start (the start-up code clears it), and a zero is the stock error reply: after a
    restart nothing of ours is called, whatever the RAM holds.
  - Every request carries a CRC-32 of itself and of the module, which the Floor compares with the module as it is
    then. Every answer carries the request's number, the module's CRC-32 and one of itself. So a module that changed after
    its window is not believed. It is noticed by its own code: one whose first instructions were written over could
    hang the Floor, as the bulk write's could. No other tool uses its place, and one program at a time uses the poke.
  - Only a WRITE request has the module write to the card: the piece whose CRC-32 is in the request, or nothing.
  - A CRC that differs does not decide: a window does. An answer that never comes stops the tool, as for any request.
"""
import os
import random
import struct
import sys
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import floor_emmc  # noqa: E402
import floor_peek  # noqa: E402
import hx_ctl  # noqa: E402

CMD = 0x1D
AT = 0x29F0A000                         # free SDRAM: the module, its data to + 0x920
WINDOW = 0x29F00000
ENTRY = 0x281C927C + 20 * CMD           # {command, NO_PARAMS, AT | 1, 0} once it is on
MODULE, TABLE_AT = 0x800, 0x400         # the bytes its own CRC-32 is of; the CRC table in them (m4/floor_check.s)
VERDICT = AT + MODULE                   # then the table's entry as fc_arm found it (4 words)
PENDING = 0x7FFFFFFF
VERDICTS = {-1: "a firmware it does not know", -2: "its command is another's", PENDING: "it did not run"}
ARM, READ_GROUP, STOCK = 0x2a4, 0x30a, 0x388              # in the module
STOCK_CRC = (0x0C084266, 0x3FBDB1CD, 0xDE8E3439, 0x729DE7E3)    # of the stock ranges listed at STOCK, 3.80
CHUNK = 0x8000                          # the longest range a request may name: the editor's task is held that long
MAGIC, UNPACK, COPY, WRITE = b"HXFC", b"HXFU", b"HXFR", b"HXFW"
DONE, DIFFERS, NO_UNPACKER = 1, 2, 3                       # what the last three give (below 0: the firmware's error)
TIMEOUT = 5                             # s
SLOTS_AT, SLOTS_LEN = floor_emmc.SLOTS_AT, floor_emmc.SLOTS_LEN
BUF = floor_emmc.BUF
SEEN = {BUF: CHUNK, SLOTS_AT: SLOTS_LEN}        # what its first answers are compared with, besides the module itself
ANSWER = 16 + SLOTS_LEN + 4
GROUP, ENTRIES = 32, 1024               # fc_read: sectors spans a call; the most a list holds here
# m4/floor_check.s assembled (tests/test_floor_check.py compares)
CODE = bytes.fromhex(
    "2de9f04182b006460f460191aff2100808684a688b6893427dd2d21a184410f8013bda2b18bfc52b06d1232a73d310f8013b002b6fd1"
    "05e0d92b18bfc42b6ad1222a68d310f8013b202b64d108f502640022835ca3540132202afad320461c21002200f0e8f8e169884254d1"
    "2068b549884218bfb449884207d00025b349884254d0b34988426cd045e0404640f60001002200f0d0f8616988423fd105462068a849"
    "884240f09680d4e90201b0f1205f37d3b0f1285f34d8b1f5004f31d800eb0102b2f1285f2cd8226900f0b4f8024608f6440320686168"
    "27c3a749312251f8040b43f8040b013af9d11c4608f64400d42100f0a0f8206008f642034df6c4001880da2000900022b9893046dff8"
    "6cc2e047002007e06ff0c80004e06ff0c90001e06ff0ca0002b0bde8f081a06889a1032251f8043b984202d0013af9d1f0e787484021"
    "002200f076f8e16803228842bed1a068834b98470222012808bf0122b6e7d4e902122069531eb3f5007fd8d2b0f5007fd5d200eb0203"
    "b3f5007fd0d87a4bb1f5007f13d3b1f5800fc9d3b1f5ec0fc6d201eb020cbcf5ec0fc1d803eb4020674b984701220028b8bf02468fe7"
    "01eb020c8445b4d803eb402003eb41215201b1e8a810a0e8a810013af9d10025019fe8e7644840f2f841002200f02bf802465f484021"
    "00f026f8a169032288427ff46eafd4e90212b1f5800f91d3b1f5ec0f8ed2531eb3f5007f8ad201eb0203b3f5ec0f85d85549e2685202"
    "544b98472169022288427ff453af5048d4e90212504b9847b7e710b50ff2c414d24329b310f0030f02d000f023f8f8e7043917d350f8"
    "043b5a40d3b254f8233083ea1222d3b254f8233083ea1222d3b254f8233083ea1222d3b254f8233083ea1222e5e7043103d000f004f8"
    "0439f9e7d04310bd10f8013b5340dbb254f8233083ea122201397047f0b581b0aff2ac2707f562740425f4e8020154f8046b0022fff7"
    "bbffb04219d1013df4d12e4c94e80f0007f6040585e80f002a4d47f001067bb951ea020303d0a9420ad1b24208d11d202070a6606560"
    "012004e06ff0000001e06ff00100c7f8000801b0f0bd70b50a4e3168002910db00eb4000084c04ebc014202507cc2ab1064b98470028"
    "03db013df7d130680130306070bd4020f0290000f2294d500010485846434858465748584655485846520020f1290080fa290020fb29"
    "00b8f02901b8f02900b0f0290000f22905b8f029955100100020f02961d90e28fd770f28c0941c2864d90e285c01000000000000a8e2"
    "0e28e402000000000000fc770f2804000000000000004c5000103000000000000000")


def crc_table():
    out = []
    for n in range(256):
        for _ in range(8):
            n = n >> 1 ^ (0xEDB88320 if n & 1 else 0)
        out.append(n)
    return struct.pack("<256I", *out)


def module():
    """The bytes to upload: the module, and its data's first words (the verdict: none yet)."""
    out = bytearray(CODE)
    for k, crc in enumerate(STOCK_CRC):
        struct.pack_into("<I", out, STOCK + 12 * k + 8, crc)
    out += bytes(TABLE_AT - len(out)) + crc_table()
    assert len(out) == MODULE
    return bytes(out) + struct.pack("<8I", PENDING, *[0] * 7)


class Odd(Exception):
    """The command did not answer as it should."""


class Check:
    def __init__(self, p):
        self.p = p
        self.crc = zlib.crc32(module()[:MODULE])
        self.number = random.getrandbits(32)
        self.busy = False               # (a request is under way at the other door, floor_unpack.Door: its answer has one place)

    def _window(self):
        pk = floor_peek.Peek(self.p.ctl)
        try:
            return pk.window(WINDOW)
        finally:
            pk.close()

    def put(self, seen=None):
        """Upload and verify. Odd: it did not arrive. seen: what a window showed at AT after ahead()."""
        code = module()
        if seen is None:
            self.p.write_bulk(AT, code)
            seen = self._window()[AT - WINDOW:][:len(code)]
        if seen != code:
            raise Odd("it did not arrive intact")
        return code

    def arm(self, seen=None):
        """Upload, verify, switch on, and compare its first answers with a window: with the one that showed the upload
        (seen: ahead()'s, filled in), else, or when they differ, with one more. Odd: not to be used."""
        seen = seen or {}
        code = self.put(seen.get(AT))
        self.p.call(AT + ARM)
        if all(seen.get(at) for at in SEEN):
            try:
                self._answers(lambda addr, n: code[:n] if addr == AT else seen[BUF][addr - BUF:][:n], seen[SLOTS_AT])
                return
            except Odd:                 # (its verdict says why, or something wrote there since)
                pass
        w = self._window()
        verdict = struct.unpack_from("<i", w, VERDICT - WINDOW)[0]
        if w[AT - WINDOW:][:MODULE] != code[:MODULE] or verdict != 1:
            raise Odd(VERDICTS.get(verdict, "it changed"))
        self._answers(lambda addr, n: w[addr - WINDOW:][:n], w[SLOTS_AT - WINDOW:][:SLOTS_LEN])

    def _answers(self, there, slots):
        """Odd when an answer is not there(address, length)'s CRC-32 with the bytes slots at SLOTS_AT."""
        for addr, n in ((AT, 0), (AT, MODULE), (BUF + 1, 4094), (BUF, CHUNK)):
            if self.ask(addr, n) != (zlib.crc32(there(addr, n)), slots):
                raise Odd("its answer is not what a window shows")

    def ask(self, addr, n, crc=0):
        """(the CRC-32 of n bytes at addr, going on from crc; the bytes at SLOTS_AT) as the Floor has them now."""
        return self.request(MAGIC, addr, n, crc, 0)

    def packet(self, kind, *words):
        """A request's 32 bytes: the kind, three words, and the last (for WRITE the unpacker's CRC-32)."""
        self.number = self.number + 1 & 0xFFFFFFFF
        req = kind + struct.pack("<6I", self.number, *words[:3], self.crc, words[3])
        return req + struct.pack("<I", zlib.crc32(req))

    def request(self, kind, *words):
        assert not self.busy
        req = self.packet(kind, *words)
        try:
            got = self.p.pacer.request(self.p.ctl.ed.request, CMD, req, timeout=TIMEOUT)
        except hx_ctl.HxError as error:         # (refused; a lost answer or link is no HxError: it stops the tool, as ever)
            raise Odd(str(error)) from error
        return self.answer(kind, got)

    def answer(self, kind, got):
        """(the result, the bytes at SLOTS_AT) of the answer to the last packet()."""
        if not isinstance(got, bytes) or len(got) != ANSWER:
            raise Odd("an answer of another kind")
        magic, number, result, own = struct.unpack_from("<4s3I", got)
        if (magic, number, own) != (kind, self.number, 0 if kind in (UNPACK, COPY) else self.crc) or \
                struct.unpack_from("<I", got, ANSWER - 4)[0] != zlib.crc32(got[:-4]):
            raise Odd("an answer that is not to this request")
        return result, got[16:16 + SLOTS_LEN]

    def look(self, addr=AT, data=b""):
        """The bytes at SLOTS_AT if the Floor holds data at addr, else None, and the command is out of use from then on."""
        try:
            crc, slots = 0, None
            for off in range(0, max(1, len(data)), CHUNK):
                crc, slots = self.ask(addr + off, min(CHUNK, len(data) - off), crc)
            if crc == zlib.crc32(data):
                return slots
            why = "a CRC-32 differs"
        except Odd as error:
            why = str(error)
        drop(self.p, why)
        return None


def drop(p, why):
    p.checker, p.check_note = None, why
    sys.stderr.write(f"the Floor's own check is not used: {why}\n")


def ahead(p):
    """Upload the module, for a start() with what a window the caller needs anyway shows of it. -> {address: length} of that."""
    if os.environ.get("HX_FLOOR_CHECK") == "0":
        return {}
    code = module()
    p.write_bulk(AT, code)
    return {AT: len(code), **SEEN}


def start(p, seen=None):
    """Put the command on the Floor and use it for the rest of p's session, if it can be. -> whether it is. seen: ahead()'s,
    filled in from the window."""
    p.checker, p.check_note = None, "HX_FLOOR_CHECK=0"
    if os.environ.get("HX_FLOOR_CHECK") == "0":
        return False
    check = Check(p)
    try:
        check.arm(seen)
    except Odd as error:
        drop(p, str(error))
        return False
    p.checker, p.check_note = check, None
    return True


def same(p, spans):
    """True when the card holds all of spans [(sector, bytes)], read now and compared by CRC-32 on the Floor. False: not
    known, ask floor_emmc.read_spans (it says which differs, or what the card's error is)."""
    todo, batch, used = [], [], 0
    fits = (floor_emmc.LOOK_A - floor_emmc.BUF - 12 * (ENTRIES + 1) - 511) // 512
    for sector, data in spans:
        assert len(data) % 512 == 0 and 0 < len(data) // 512 <= fits and sector >= 0
        if batch and (used + len(data) // 512 > fits or len(batch) == ENTRIES):
            todo.append(batch)
            batch, used = [], 0
        batch.append((sector, data))
        used += len(data) // 512
    return all(_same(p, b) for b in todo + [batch] if b)


def _same(p, spans):
    check = getattr(p, "checker", None)
    if check is None:
        return False
    size = 12 * (len(spans) + 1)
    room = floor_emmc.BUF + (size + 511) // 512 * 512
    entries, at = b"", room
    for sector, data in spans:
        entries += struct.pack("<3I", at, sector, len(data) // 512)
        at += len(data)
    assert at <= floor_emmc.LOOK_A
    entries += bytes(12)
    p.write_bulk(floor_emmc.BUF, entries)
    p.write(floor_emmc.RESULT, bytes(4))
    if check.look(floor_emmc.BUF, entries) is None:
        return False
    groups = -(-len(spans) // GROUP)
    for k in range(groups):
        p.call(AT + READ_GROUP, k)
    slots = check.look(room, b"".join(data for _, data in spans))
    return slots is not None and struct.unpack_from("<i", slots, floor_emmc.RESULT - SLOTS_AT)[0] == groups


def look(peek):
    """What fc_arm will look at, as windows show it (all but the sector read, which no window reaches): [(what, fine)]."""
    out = []
    for k, crc in enumerate(STOCK_CRC):
        addr, n = struct.unpack_from("<2I", CODE, STOCK + 12 * k)
        if floor_peek.LO <= addr:
            out.append((f"stock code at {addr:#x}", zlib.crc32(peek.read(addr, n)) == crc))
    return out + [(f"the place of command {CMD:#x} is free", not any(peek.read(ENTRY + 4, 12)))]


def main():
    import floor_poke
    what = sys.argv[1:]
    if what not in (["look"], ["put"], ["try"], ["read"]):
        sys.exit(__doc__)
    if what == ["look"]:
        pk = floor_peek.Peek()
        try:
            found = look(pk)
        finally:
            pk.close()
        for name, fine in found:
            print(f"{name}: {'yes' if fine else 'NO'}")
        sys.exit(0 if all(fine for _, fine in found) else 1)
    os.environ.pop("HX_FLOOR_CHECK", None)
    with floor_poke.Poke() as p:
        p.enable_bulk()
        if what == ["put"]:
            try:
                Check(p).put()
            except Odd as error:
                sys.exit(str(error))
            print("the module arrived intact; it has not been run")
            return
        t = time.perf_counter()
        if not start(p):
            sys.exit(1)
        print(f"on the Floor, and its first answers are right ({time.perf_counter() - t:.1f} s)", flush=True)
        check = p.checker
        if what == ["read"]:
            spans = [(0x400000 + 8 * k, 8) for k in range(56)]
            want = floor_emmc.read_spans(p, spans)
            t = time.perf_counter()
            if not same(p, [(s, d) for (s, _), d in zip(spans, want)]):
                sys.exit("not the same as the windows showed")
            print(f"{len(spans)} x 8 sectors read and compared in {time.perf_counter() - t:.2f} s: the same")
            return
        data = os.urandom(floor_emmc.MAX * 512)
        p.write_bulk(floor_emmc.BUF, data)
        for n in (0, 1, 16, 4095, 4096, CHUNK):
            t = time.perf_counter()
            crc, _ = check.ask(floor_emmc.BUF, n)
            print(f"{n:7} bytes: {1000 * (time.perf_counter() - t):6.1f} ms, "
                  + ("right" if crc == zlib.crc32(data[:n]) else "WRONG"), flush=True)
        t = time.perf_counter()
        fine = check.look(floor_emmc.BUF, data) is not None
        print(f"{len(data):7} bytes: {1000 * (time.perf_counter() - t):6.1f} ms, {'right' if fine else 'WRONG'}", flush=True)
        shown = check._window()[floor_emmc.BUF - WINDOW:][:len(data)] == data
        print("a window shows " + ("the same bytes" if shown else "OTHER BYTES"))
        try:
            check.ask(0x40000000, 4)
            print("a range outside SDRAM: ANSWERED")
        except Odd as error:
            print(f"a range outside SDRAM: refused ({error})")


if __name__ == "__main__":
    main()
