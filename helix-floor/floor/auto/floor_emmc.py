"""Read the Helix Floor's eMMC live (read only), through the poke: a small stub calls the firmware's own sector read
(0x1000504c(buffer, sector, count): bounds-checked against the card, under the card's mutex) into free SDRAM, then
the peek reads it back. Nothing is written to the eMMC.

  floor_emmc.py read SECTOR COUNT FILE     COUNT sectors (512 B) from SECTOR into FILE
  floor_emmc.py scan SECTOR [SECTOR ...]   for each, 64 sectors: blank (all 0x00 / all 0xff) or not
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import floor_peek  # noqa: E402
import floor_poke  # noqa: E402

READ = 0x1000504D               # (buffer, sector, count) -> >= 0 (512 for one sector on the Floor, 2026-12-09) or < 0
STUB = 0x29F02000
BUF = 0x29F20000                # a peek window (128 KB aligned) in free SDRAM
LOOK_A = 0x29F60000             # look_boot.VA: Look A's boot module, then its meters, font and screen parts (to 0x29FA0000)
RESULT = STUB + 0x40
PENDING = 0x7FFFFFFF            # the result word before the call: still this afterwards = the stub did not run
MAX = (LOOK_A - BUF) // 512     # 512 sectors a transfer: the buffer must end below Look A. (It was 0x29F40000 + 1280
assert STUB + 0x100 <= BUF and BUF + MAX * 512 <= LOOK_A    # sectors, to 0x29FE0000: over Look A's running code, which
                                                            # froze a Floor with Look A installed, 2026-12-02.)


def stub(sector, count):
    """push {r4, lr}; ldr r0-r3 (buffer, sector, count, READ); blx r3; ldr r1, =RESULT; str r0, [r1]; pop {r4, pc}"""
    code = struct.pack("<12H", 0xB510, 0x4805, 0x4905, 0x4A06, 0x4B06, 0x4798, 0x4906, 0x6008, 0xBD10, 0xBF00, 0xBF00, 0)
    return code + struct.pack("<5I", BUF, sector, count, READ, RESULT)


WRITE = 0x10005195              # (buffer, sector, count) -> >= 0 (perhaps not 0, as READ) or < 0
WRITE_LO = 0x400000             # writes only here and above: past every partition (the last ends at 0x3b7607)
STORE_RESERVED = (0x3C0000, 0x3F0200)   # sectors, end exclusive: the captures store (nam_store BASE_SEC..END_SEC: rJFS,
                                        # 129 x 0x100) and the version region right after it (END_SEC..VEND_SEC: 641 x
                                        # 0x100, #76 part 3); never written here
assert STORE_RESERVED[1] <= WRITE_LO, "WRITE_LO must stay above the reserved store range"


def reserved(sector, count):
    """True if sectors [sector, sector + count) touch the reserved store range."""
    return sector < STORE_RESERVED[1] and STORE_RESERVED[0] < sector + max(count, 1)


def write(p, sector, data):
    """Write data (a whole number of sectors) at sector: only at WRITE_LO or above, below the card's end. More than MAX
    sectors go in pieces, each sent, checked and written on its own."""
    assert len(data) % 512 == 0 and len(data) > 0
    assert WRITE_LO <= sector and sector + len(data) // 512 <= 0x760000, hex(sector)
    for off in range(0, len(data), MAX * 512):
        _write(p, sector + off // 512, data[off:off + MAX * 512])


def _write(p, sector, data):
    assert len(data) % 512 == 0 and 0 < len(data) // 512 <= MAX and BUF + len(data) <= LOOK_A
    count = len(data) // 512
    assert not reserved(sector, count), f"{sector:#x} x {count} touches the reserved store range "         f"{STORE_RESERVED[0]:#x}..{STORE_RESERVED[1]:#x}: refused, nothing written"
    assert WRITE_LO <= sector and sector + count <= 0x760000, hex(sector)
    p.write_bulk(BUF, data)
    code = bytearray(stub(sector, count))
    struct.pack_into("<I", code, 24 + 12, WRITE)
    p.write_bulk(STUB, bytes(code))
    p.write(RESULT, struct.pack("<I", PENDING))
    pk = floor_peek.Peek(p.ctl)                  # the stub as it stands in RAM, and the data, before anything is written to the card
    try:
        w = pk.window(0x29F00000)
        assert w[STUB - 0x29F00000:][:len(code)] == bytes(code), "the write stub did not arrive intact: nothing written"
        assert pk.window(BUF)[:len(data)] == data, "the data did not arrive intact: nothing written"
    finally:
        pk.close()
    p.call(STUB)
    pk = floor_peek.Peek(p.ctl)
    try:
        res = struct.unpack_from("<i", pk.window(0x29F00000), RESULT - 0x29F00000)[0]
    finally:
        pk.close()
    if res == PENDING:
        raise SystemExit(f"write {sector:#x} x {count}: the stub did not run (no result)")
    if res < 0:
        raise SystemExit(f"write {sector:#x} x {count}: error {res}")


# A link of write_many's chain: like stub(), but it first loads the word at `gate` (the previous link's result) and
# returns at once, its own result left PENDING, unless that word is a success: 0 <= word < PENDING (one unsigned compare
# with PENDING: a negative word is above it). So once a link fails (an error < 0, a link that did not run, or the check
# finding the card not as expected, -1), nothing after it runs: the manifest is never written after a header that was
# not. (Success is not 0: the Floor's READ gave 512 for a one-sector read on 2026-12-09, and the first chain, which
# gated on 0, stopped after its first read on every save. The firmware's own callers all test < 0.)
#   00 push {r4, lr}       02 ldr r1, =gate   04 ldr r0, [r1]    06 ldr r2, =PENDING  08 cmp r0, r2   0a bhs 1a
#   0c ldr r0, =buffer     0e ldr r1, =sector 10 ldr r2, =count  12 ldr r3, =fn       14 blx r3
#   16 ldr r1, =result     18 str r0, [r1]    1a pop {r4, pc}    1c literals (7 words)
CHAIN = struct.pack("<14H", 0xB510, 0x490B, 0x6808, 0x4A0B, 0x4290, 0xD206, 0x4803, 0x4904, 0x4A04, 0x4B05, 0x4798,
                    0x4905, 0x6008, 0xBD10)
CHAIN_LIT = len(CHAIN)                  # 28: buffer, sector, count, fn, result, gate, PENDING


def link(buffer, sector, count, fn, result, gate):
    """One link of the chain (fn(buffer, sector, count) -> >= 0 or < 0), 56 bytes, at a 4-byte aligned address."""
    return CHAIN + struct.pack("<7I", buffer, sector, count, fn, result, gate, PENDING)


def ok(res):
    """A link's result word that lets the next link run (as the link's own gate tests it)."""
    return 0 <= res < PENDING


# The chain's check (fn of a link: (a, b, n) -> 0 when the n bytes at a and b are equal, -1 when not, which stops the
# chain like an error; n > 0, a multiple of 4, both word aligned). It compares what the card holds, read just before by
# the links in front of it, with what the PC's state says it holds.
#   00 push {r4, lr}   02 ldr r3, [r0]   04 ldr r4, [r1]   06 cmp r3, r4    08 bne 16       0a adds r0, #4
#   0c adds r1, #4     0e subs r2, #4    10 bne 02         12 movs r0, #0   14 pop {r4, pc}  16 movs r0, #1
#   18 negs r0, r0     1a pop {r4, pc}
SAME = struct.pack("<14H", 0xB510, 0x6803, 0x680C, 0x42A3, 0xD105, 0x3004, 0x3104, 0x3A04, 0xD1F7, 0x2000, 0xBD10,
                   0x2001, 0x4240, 0xBD10)
DIFFER = -1                             # SAME's result when the card is not as expected


class NotWritten(SystemExit):
    """write_many wrote nothing: `why` "not-intact" (the buffer not as sent: the fast transfer is gone, the Floor
    restarted) or "changed" (the card does not hold what the caller expected: someone else wrote it)."""

    def __init__(self, why, message):
        super().__init__(message)
        self.why, self.written, self.not_written = why, [], None


class WriteFailed(SystemExit):
    """write_many stopped part way: `written` the spans' indexes that were written, `not_written` the rest (the first
    of them failed; those after it did not run). error: the card's error, None when the link did not run at all."""

    def __init__(self, message, written, not_written, error):
        super().__init__(message)
        self.why, self.written, self.not_written, self.error = "write-failed", written, not_written, error


def write_many(p, spans, expect=(), pause=None, between=None, commit=None):
    """Write several spans [(sector, data)] with two peek windows in all (write() takes three a span): the live look's
    save (floor_look.py live), whose few header, scene table and manifest sectors would otherwise cost about 2 s of
    window each, every one of them a wait for HX Edit's replies through the link bridge.

    Everything goes into BUF, where nothing else lives: each span's data, the bytes `expect` [(sector, data)] says the
    card holds now, room to read them into, the check (SAME), a chain of links, then the result words (all PENDING but
    the first, 0, which the first link waits on). One window shows all of it and is checked against what was sent before
    anything is called, so nothing runs (and nothing is written) unless it all arrived intact. Then the chain runs: a
    read of each expected span, the check of all of them against `expect`, and a write a span, each link only when the
    one before it succeeded (>= 0: the Floor's READ gives 512 a sector, not 0). So a card that no longer holds what the caller's state says gets nothing written (someone wrote
    it since: NotWritten "changed"), and a span that fails stops the ones after it (WriteFailed, with which were
    written). pause(): called after the chain, before the window that reads the results (the gap HX Edit's replies get
    between two windows). between(): called once the buffer is uploaded, before the first window; commit(): once that
    window has checked the buffer, just before the chain. Either returning False puts the save off (NotWritten
    "put-off": nothing is written, nothing was called). Both let the caller use the link for other requests meanwhile (the live
    look's changes), which must not touch BUF. Same bounds as write(): WRITE_LO and up, below the card's end, the buffer
    below Look A. Needs the fast transfer (p.bulk)."""
    expect = list(expect)
    assert 0 < len(spans) and len(spans) + len(expect) <= 24
    offs, at = [], 0
    for sector, data in spans:
        assert len(data) % 512 == 0 and len(data) > 0
        assert not reserved(sector, len(data) // 512), f"{sector:#x} touches the reserved store range: refused, nothing written"
        assert WRITE_LO <= sector and sector + len(data) // 512 <= 0x760000, hex(sector)
        offs.append(at)
        at += len(data)
    known = at                                  # the expected bytes, then the room the reads fill, as long
    total = sum(len(d) for _, d in expect)
    for sector, data in expect:
        assert len(data) % 512 == 0 and len(data) > 0 and 0 <= sector, hex(sector)
    room = known + total
    same = BUF + room + total
    links = same + len(SAME) + 4                # (64 bytes a link: 56 used, the rest padding)
    n = len(expect) + (1 if expect else 0) + len(spans)
    results = links + 64 * n                    # result words: [go = 0] then one a link
    end = results + 4 * (n + 1)
    assert end <= LOOK_A and end - 0x29F00000 <= floor_peek.FRAME, "the spans do not fit the buffer"
    want = bytearray(end - BUF)
    chain = []
    at = 0
    for sector, data in expect:
        want[known + at:known + at + len(data)] = data
        chain.append((BUF + room + at, sector, len(data) // 512, READ))
        at += len(data)
    if expect:
        chain.append((BUF + known, BUF + room, total, same | 1))
    for (sector, data), off in zip(spans, offs):
        want[off:off + len(data)] = data
        chain.append((BUF + off, sector, len(data) // 512, WRITE))
    want[same - BUF:same - BUF + len(SAME)] = SAME
    for k, (buffer, arg, count, fn) in enumerate(chain):
        code = link(buffer, arg, count, fn, results + 4 * (k + 1), results + 4 * k)
        want[links - BUF + 64 * k:links - BUF + 64 * k + len(code)] = code
        struct.pack_into("<I", want, results - BUF + 4 * (k + 1), PENDING)
    p.write_bulk(BUF, bytes(want))
    if between and between() is False:
        raise NotWritten("put-off", "put off before the first window: nothing written")
    pk = floor_peek.Peek(p.ctl)
    try:
        w = pk.window(0x29F00000)
    finally:
        pk.close()
    if w[BUF - 0x29F00000:end - 0x29F00000] != want:
        raise NotWritten("not-intact", "the eMMC write's data or stubs did not arrive intact: nothing written")
    if commit and not commit():
        raise NotWritten("put-off", "put off before the chain: nothing written")
    for k in range(n):
        p.call(links + 64 * k)
    if pause:
        pause()
    pk = floor_peek.Peek(p.ctl)
    try:
        w = pk.window(0x29F00000)
    finally:
        pk.close()
    res = [struct.unpack_from("<i", w, results + 4 * (k + 1) - 0x29F00000)[0] for k in range(n)]
    checks = len(expect) + (1 if expect else 0)
    for k, (sector, data) in enumerate(expect):
        if not ok(res[k]):
            raise NotWritten("check-failed", f"read {sector:#x} x {len(data) // 512} for the check: "
                             + ("the stub did not run (no result)" if res[k] == PENDING else f"error {res[k]}")
                             + ": nothing written")
    if expect and res[len(expect)] == DIFFER:
        raise NotWritten("changed", "the eMMC does not hold what the state says (written since it was read): nothing written")
    if expect and res[len(expect)] != 0:
        raise NotWritten("check-failed", "the check " + ("did not run (no result)" if res[len(expect)] == PENDING
                                                         else f"gave {res[len(expect)]}") + ": nothing written")
    written = [k for k in range(len(spans)) if ok(res[checks + k])]
    if len(written) < len(spans):
        k = len(written)
        assert written == list(range(k))       # (a link runs only after the one before it succeeded)
        sector, data = spans[k]
        error = None if res[checks + k] == PENDING else res[checks + k]
        how = "the stub did not run (no result)" if error is None else f"error {error}"
        raise WriteFailed(f"write {sector:#x} x {len(data) // 512}: {how}; written: {written or 'none'}, not written: "
                          f"{list(range(k, len(spans)))}", written, list(range(k, len(spans))), error)


def read(p, sector, count):
    """p: a floor_poke.Poke with the bulk write enabled. More than MAX sectors are read in pieces."""
    assert count > 0
    return b"".join(_read(p, sector + k, min(MAX, count - k)) for k in range(0, count, MAX))


def _read(p, sector, count):
    assert 0 < count <= MAX and BUF + count * 512 <= LOOK_A
    p.write_bulk(STUB, stub(sector, count))
    p.write(RESULT, struct.pack("<I", PENDING))
    p.call(STUB)
    pk = floor_peek.Peek(p.ctl)         # one USB session for both (many in a row once left the unit deaf to the PC)
    try:
        res = struct.unpack_from("<i", pk.window(0x29F00000), RESULT - 0x29F00000)[0]
        data = pk.window(BUF)[:count * 512]
    finally:
        pk.close()
    if res == PENDING:
        raise SystemExit(f"read {sector:#x} x {count}: the stub did not run (no result)")
    if res < 0:
        raise SystemExit(f"read {sector:#x} x {count}: error {res}")
    return data


def read_many(p, spans, seen=None):
    """[bytes] for each (sector, count) in spans, with one peek window for all of them (a window is ~2 s; read() takes two
    a call). Works without the fast transfer, so without the developer file: the stub goes in by the poke's single-byte
    writes (the whole stub once, then 20 bytes of literals a span), each span to its own place in BUF and its own result
    word. The window then shows the stub (checked: a build without the poke writes nothing), every result and the data.
    seen: {address: length} of other bytes in that window (0x29F00000 on), filled in with what it shows: a check of
    something else the caller wrote there, at no extra window."""
    assert 0 < len(spans) <= 16
    offs, at = [], 0
    for sector, count in spans:
        assert 0 < count and sector >= 0
        offs.append(at)
        at += count * 512
    assert BUF + at <= LOOK_A and BUF - 0x29F00000 + at <= floor_peek.FRAME, "the spans do not fit one window"
    put = p.write_bulk if getattr(p, "bulk", False) else p.write
    code = None
    for k, ((sector, count), off) in enumerate(zip(spans, offs)):
        new = bytearray(stub(sector, count))
        struct.pack_into("<I", new, 24, BUF + off)
        struct.pack_into("<I", new, 40, RESULT + 4 * k)
        if code is None:
            put(STUB, bytes(new))
        else:
            put(STUB + 24, bytes(new[24:]))
        code = bytes(new)
        put(RESULT + 4 * k, struct.pack("<I", PENDING))
        p.call(STUB)
    pk = floor_peek.Peek(p.ctl)
    try:
        w = pk.window(0x29F00000)
    finally:
        pk.close()
    for addr in list(seen or ()):
        assert 0x29F00000 <= addr and addr + seen[addr] <= 0x29F00000 + len(w)
        seen[addr] = bytes(w[addr - 0x29F00000:addr - 0x29F00000 + seen[addr]])
    if w[STUB - 0x29F00000:][:len(code)] != code:
        raise SystemExit("the read stub did not arrive (a build without the poke?): nothing read")
    out = []
    for k, ((sector, count), off) in enumerate(zip(spans, offs)):
        res = struct.unpack_from("<i", w, RESULT + 4 * k - 0x29F00000)[0]
        if res == PENDING:
            raise SystemExit(f"read {sector:#x} x {count}: the stub did not run (no result)")
        if res < 0:
            raise SystemExit(f"read {sector:#x} x {count}: error {res}")
        out.append(bytes(w[BUF - 0x29F00000 + off:BUF - 0x29F00000 + off + count * 512]))
    return out


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    if a[0] not in ("read", "scan"):
        sys.exit(__doc__)
    with floor_poke.Poke() as p:
        p.enable_bulk()
        if a[0] == "read":
            data = read(p, int(a[1], 0), int(a[2], 0))
            open(a[3], "wb").write(data)
            print(f"{len(data)} bytes")
        else:
            for s in a[1:]:
                d = read(p, int(s, 0), 64)
                kind = "blank 00" if not any(d) else "blank ff" if d == b"\xff" * len(d) else "DATA"
                print(f"{int(s, 0):#9x}: {kind}  first bytes {d[:16].hex()}", flush=True)


if __name__ == "__main__":
    main()
