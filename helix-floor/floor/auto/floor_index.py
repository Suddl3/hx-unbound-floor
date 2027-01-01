"""The Floor's picture index (HXPH): a hash of every picture, background and chain icon a send put on the Floor, kept on the
Floor itself, so the next send can skip what is already there (floor_look.py send; docs/PICTURE_STORE.md "Picture index").

Two slots of 64 sectors, at SLOTS (0x45ff70 and 0x45ffb0), just below the manifest. Only one of them counts: the one whose
digest the manifest's sectors name. A new index always goes to the other slot, so a write cut off never spoils the one
that counts. Layout of a slot, little-endian:

    0  "HXPH"
    4  u16 format (1)
    6  u16 r, the number of runs
    8  r x (u32 first sector, u32 sectors a unit, u32 units), then 12 bytes a unit, in the runs' order: the first 12 bytes
       of the SHA-256 of the unit's sectors, or zeros: not known (a send was about to write it)
    then zeros to the end of its sector (what an older index left after it means nothing)

The digest is the first 12 bytes of the SHA-256 of all of that (without the zeros after it), as hex. Who names it:
  - a finished send's manifest: "index" in its JSON (floor_manifest.py). Every tool that rewrites pictures clears or replaces
    the manifest, and one that knows no index leaves the key out: then nothing is known, and a send writes everything.
  - while a send runs, the open mark, in the manifest's sectors: "HXMF" with an empty text (so every tool reads a damaged
    manifest: no finished send, but a place that is ours), then "HXPH", the digest of an index with zeros for
    everything the send writes, 8 random bytes (this send and no other: RECORD.partial names them) and a CRC-32. A send that stops leaves it, and the next one, from any PC, still knows the rest.

Pure Python: nothing here talks to the Floor.
"""
import hashlib
import os
import struct
import zlib

SLOT_SECTORS = 64
SLOTS = (0x45FF70, 0x45FFB0)
SIZE = SLOT_SECTORS * 512
MAGIC = b"HXPH"
FORMAT = 1
HASH = 12
OWN = 8
UNKNOWN = bytes(HASH)
MARK_HEAD = b"HXMF" + struct.pack("<HH", 1, 0)
MARK_HEAD += struct.pack("<I", zlib.crc32(MARK_HEAD) & 0xFFFFFFFF) + MAGIC


def unit_hash(data):
    return hashlib.sha256(data).digest()[:HASH]


def pack(units):
    """(the sectors to write at a slot, its digest) for units [(sector, sectors, hash or None)], or (None, None) when they
    do not fit in one."""
    runs, hashes = [], b""
    for sector, count, h in units:
        if runs and runs[-1][1] == count and sector == runs[-1][0] + count * runs[-1][2]:
            runs[-1][2] += 1
        else:
            runs.append([sector, count, 1])
        hashes += h or UNKNOWN
    raw = MAGIC + struct.pack("<HH", FORMAT, len(runs)) + b"".join(struct.pack("<3I", *r) for r in runs) + hashes
    if len(raw) > SIZE or len(runs) > 0xFFFF:
        return None, None
    return raw + bytes(-len(raw) % 512), unit_hash(raw).hex()


def parse(blob):
    """({(sector, sectors): hash, None where it is not known}, digest) of a slot, or None: no index of this format."""
    blob = bytes(blob)
    if blob[:4] != MAGIC or len(blob) < 8:
        return None
    fmt, n = struct.unpack_from("<HH", blob, 4)
    at = 8 + 12 * n
    if fmt != FORMAT or at > len(blob):
        return None
    runs = [struct.unpack_from("<3I", blob, 8 + 12 * k) for k in range(n)]
    end = at + HASH * sum(r[2] for r in runs)
    if end > len(blob):
        return None
    units = {}
    for sector, count, many in runs:
        for k in range(many):
            h = blob[at:at + HASH]
            units[sector + k * count, count] = None if h == UNKNOWN else h
            at += HASH
    return units, unit_hash(blob[:end]).hex()


def ours(blob):
    """Whether a slot may be written: blank, or an index of whatever format."""
    blob = bytes(blob)
    return blob[:4] == MAGIC or not blob.strip(b"\0") or not blob.strip(b"\xff")


def new_name(digest):
    """The open mark's name for a send that begins: its index's digest and 8 bytes no other send has."""
    return digest + os.urandom(OWN).hex()


def mark(name, size):
    """The manifest's sectors (size bytes) while a send runs."""
    raw = MARK_HEAD + bytes.fromhex(name)
    raw += struct.pack("<I", zlib.crc32(raw) & 0xFFFFFFFF)
    return raw + bytes(size - len(raw))


def marked(blob):
    """The name in an open mark (it starts with the index's digest, 2 * HASH digits), else None."""
    blob, n = bytes(blob), len(MARK_HEAD) + HASH + OWN
    if blob[:len(MARK_HEAD)] != MARK_HEAD or blob[n:n + 4] != struct.pack("<I", zlib.crc32(blob[:n]) & 0xFFFFFFFF):
        return None
    return blob[len(MARK_HEAD):n].hex()


def place(hashes, first, known):
    """Where the capture pictures go: [index of each], for their hashes in the standard order, when their places are
    first .. first + len(hashes) - 1 and known {index: hash} is on the Floor. One that is there keeps its place; the
    others fill the places left, in order. So one more picture is one write (at the end), one less at most one (the last
    fills the gap). Nothing known: the standard order."""
    free = {}
    for i in range(first, first + len(hashes)):
        if known.get(i) is not None:
            free.setdefault(known[i], []).append(i)
    out = [None] * len(hashes)
    for k, h in enumerate(hashes):
        if first + k in free.get(h, ()):            # (its standard place first: twice the same bytes stay in order)
            out[k] = first + k
            free[h].remove(first + k)
    for k, h in enumerate(hashes):
        if out[k] is None and free.get(h):
            out[k] = free[h].pop(0)
    left = iter(sorted(set(range(first, first + len(hashes))) - set(out)))
    return [i if i is not None else next(left) for i in out]
