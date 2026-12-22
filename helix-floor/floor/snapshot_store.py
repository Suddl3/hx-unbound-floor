"""The Floor's per-snapshot store as the UI keeps it (firmware 3.80.0), read from session 1 / recording F dumps
(firmware-tests\\snapshot-keep-20261220\\floor1, floorF; KEEP-DESIGN.md) and from the disassembly of the stock's own
writers. Offline helpers only: no hardware.

Eight snapshot records of REC bytes from REC0 (UI model 0x28180750 + 0xd49a). Record k: at +ENT_OFF a COMPACT list of
entries of ENT bytes, its length the byte COUNT (one count for all eight records), and at +NAME_OFF the snapshot's name.
An entry: {the controller-table row it belongs to (row byte), the value's type (2 int, 3 float, ...), u32 value
little-endian (unaligned), a byte (+6; a footswitch's, untouched for the snapshot controller)}. The entry for row j is
found by its row byte among the first COUNT entries, never at index j. The active snapshot (0-based) is the byte
SNAP_NOW. The stock's writers (3.80.0 disassembly):
- 0x280d9c34(store, row, {type, value}): looks for the row in the PLAYING record (SNAP_NOW); found: writes type and value
  there only; not found: appends {row, type, value} at index COUNT in all eight records, COUNT + 1 (no bound check: the
  64 table rows bound it). Called by the Controller knob's assignment 0x280a8d68 (a snapshot row: at once, in the call)
  and by the knob turn path (0x280a852c). -> update / append.
- 0x280da8d4(store, row): finds the row's index i in record 0; in all eight records shifts entries i+1..COUNT-1 down one
  (row byte, the +6 byte, then type and value), the last entry's row byte 0x18 and +6 0; COUNT - 1. -> remove.
Bytes past COUNT are stale (0x40 from a blank preset, 0x18 after a removal, old values): never read.

What the recordings show (whole-SDRAM diff D0 / D1 of recording F): a knob turn on snapshot 3 changed only snapshot 3's
entry (update, found). The type change (the Version step) removes the block's rows in row order (recording F: rows 0
and 1, both entries end 0x18 with Input's value: remove(0), then remove(1)); a press-and-turn re-creates the row at the
first free table row and appends its entry with the value of the moment in all eight records (recording F: COUNT was 0,
so index 0 = row 0, which is why the first model, entry j = row j, matched).
Recording G (2026-12-21, recordingG/floor G0..G6: the table .. SNAP_NOW, COUNT included) confirmed it on the unit byte
for byte (test_the_model_replays_recording_g): COUNT at 0x2818f2b1; appends at COUNT in all eight records (the playing
one then updated by the turn); a type change removing two rows that sit between the NAM rows, the list shifted down;
an append for row 1 at index 2; a turn writing the playing record only; a block removed. Still assumptions: that
nothing else reorders the list (a snapshot copy / swap, a block move) and the removal order of more than two rows of
one block (row order).
"""
import struct

UI_MODEL = 0x28180750
TABLE = UI_MODEL + 0x14C                # 0x2818089c, 64 rows of 0x48 B
ROW, NROW = 0x48, 64
REC0 = 0x2818DBEA                       # UI_MODEL + 0xd49a
REC, NSNAP = 0x2D4, 8
ENT_OFF, ENT, NENT = 0x4E, 7, 64
NAME_OFF = 0x2C4
SNAP_NOW = 0x2818F2B3                   # REC0 + 8 REC + 0x29
COUNT = 0x2818F2B1                      # REC0 + 8 REC + 0x27: the entries in each record's list (store + 0x16d5)
FREE, DROPPED = 0x40, 0x18
SNAP_CTL = 0x13
SPAN = NSNAP * REC                      # 0x16a0: all eight records


def entry_addr(k, j):
    """Snapshot k's (0-based) entry at index j of its list (not row j: find)."""
    assert 0 <= k < NSNAP and 0 <= j < NENT
    return REC0 + REC * k + ENT_OFF + ENT * j


def value_addr(k, j):
    return entry_addr(k, j) + 2


def decode_entry(e):
    """7 bytes -> (row byte, type, value: float for type 3, else the u32)."""
    t = e[1]
    v = struct.unpack_from("<f", e, 2)[0] if t == 3 else struct.unpack_from("<I", e, 2)[0]
    return e[0], t, v


def encode_value(t, v):
    return struct.pack("<f", v) if t == 3 else struct.pack("<I", v)


def name(recs, k, base=REC0):
    o = REC * k + NAME_OFF + (REC0 - base)
    return recs[o:o + 16].split(b"\0")[0].decode("ascii", "replace")


def entries(recs, n=None, base=REC0):
    """recs: the bytes read from `base` (covering REC0 .. REC0 + SPAN). n the COUNT -> {k: {row: (row, type, value)}}
    of the list's first n entries. n None (a raw dump without its COUNT): {k: {index: ..}} of the entries that are
    not FREE."""
    out = {}
    for k in range(NSNAP):
        d = {}
        for j in range(NENT if n is None else n):
            o = entry_addr(k, j) - base
            e = decode_entry(recs[o:o + ENT])
            if n is None:
                if e[0] != FREE:
                    d[j] = e
            else:
                d.setdefault(e[0], e)
        out[k] = d
    return out


def find(recs, n, k, row):
    """The index of record k's entry for `row` among the first n, else None (as 0x280d9c34 / 0x280da8d4 look)."""
    for i in range(n):
        if recs[entry_addr(k, i) - REC0] == row:
            return i
    return None


def entry(recs, n, k, row):
    """Record k's 7 bytes for `row`, else None."""
    i = find(recs, n, k, row)
    return None if i is None else bytes(recs[entry_addr(k, i) - REC0:entry_addr(k, i) - REC0 + ENT])


def append(recs, n, row, rtype, value):
    """0x280d9c34 when the row is not in the playing record: {row, type, value} at index n of all eight records (the
    +6 byte left as it was), -> n + 1."""
    for k in range(NSNAP):
        o = entry_addr(k, n) - REC0
        recs[o:o + 6] = bytes([row, rtype]) + struct.pack("<I", value)
    return n + 1


def update(recs, n, now, row, rtype, value):
    """0x280d9c34: the row found in the playing record `now`: its type and value there only; else append. -> n."""
    i = find(recs, n, now, row)
    if i is None:
        return append(recs, n, row, rtype, value)
    o = entry_addr(now, i) - REC0 + 1
    recs[o:o + 5] = bytes([rtype]) + struct.pack("<I", value)
    return n


def remove(recs, n, row):
    """0x280da8d4: the row's index i in record 0; every record's entries i+1..n-1 one down, the last one's row byte
    DROPPED (0x18) and +6 0. -> n - 1 (n when the row has no entry)."""
    i = find(recs, n, 0, row)
    if i is None:
        return n
    for k in range(NSNAP):
        for m in range(i, n - 1):
            d, s = entry_addr(k, m) - REC0, entry_addr(k, m + 1) - REC0
            recs[d:d + ENT] = recs[s:s + ENT]
        o = entry_addr(k, n - 1) - REC0
        recs[o], recs[o + 6] = DROPPED, 0
    return n - 1


def block_rows(table, block):
    """The used rows of the block's parameters (erow_of's test), in row order."""
    out = []
    for j in range(NROW):
        r = table[ROW * j:ROW * (j + 1)]
        if r[0x44] != FREE and not r[0x28] and not r[0x46] and struct.unpack_from("<I", r, 0x2C)[0] == block:
            out.append(j)
    return out


# ---- the stock's own changes, as recording F saw them (floorF rec-N / tab-N; test_snapshot_store replays them) ----
def drop(table, recs, block, n):
    """The stock type change on `block` (rec-1 -> rec-2, tab-1 -> tab-2): its rows freed (links, controller, both bounds
    cleared; +0x44 FREE, +0x45 0; the slot and the rest stay) and each one's entry removed (remove), in row order
    (recording F's two rows; more rows: assumed). table, recs: bytearrays (TABLE.., REC0..). -> (rows, n)."""
    rows = block_rows(table, block)
    for j in rows:
        n = remove(recs, n, j)
    for j in rows:
        o = ROW * j
        for a, m in ((0x00, 8), (0x10, 4), (0x18, 16)):
            table[o + a:o + a + m] = bytes(m)
        table[o + 0x44], table[o + 0x45] = FREE, 0
    return rows, n


def recreate(table, recs, n, ctl, word, block, slot, byte, x, rtype, value, lo, hi, fill=True):
    """The Controller knob's assignment 0x280a8d68 (press-and-turn: tab-2 -> tab-3, rec-2 -> rec-3 before the turn's own
    write): the first free row j gets the entry ({rtype, lo} {rtype, hi} its bounds, +0x44 j, +0x45 1) and its entry is
    appended to every record with the value of the moment {j, rtype, value} (0x280a8f98: 0x280d9c34 in the call; fill
    False leaves that out, for a stand-in of a late fill). -> (j, n) (j None: no free row). value / lo / hi: u32 words."""
    for j in range(NROW):
        o = ROW * j
        if table[o + 0x44] == FREE:
            break
    else:
        return None, n
    r = bytearray(table[o:o + ROW])
    r[0:8] = struct.pack("<II", TABLE + o, TABLE + o)        # the links: the list's own (not compared)
    r[0x10:0x14] = struct.pack("<I", ctl)
    struct.pack_into("<I", r, 0x14, word)
    r[0x18:0x28] = bytes([rtype, 0, 0, 0]) + struct.pack("<I", lo) + bytes([rtype, 0, 0, 0]) + struct.pack("<I", hi)
    r[0x28] = 0
    struct.pack_into("<IiI", r, 0x2C, block, -3 if x else -2, slot)
    r[0x38] = byte
    struct.pack_into("<I", r, 0x3C, x)
    r[0x44], r[0x45], r[0x46] = j, 1, 0
    table[o:o + ROW] = r
    if fill:
        n = append(recs, n, j, rtype, value)
    return j, n


def set_value(recs, k, j, value):
    """A knob turn on snapshot k (playing): its record's entry at index j follows (rec-0 -> rec-1, and the turn after
    rec-3's re-create; update finds it by row)."""
    o = entry_addr(k, j) - REC0 + 2
    recs[o:o + 4] = struct.pack("<I", value)


def snap_rows(table, block):
    """The controller table's bytes (NROW rows from TABLE) -> {row j: parameter slot} of the block's snapshot entries
    (used rows: +0x44 not FREE, +0x28 0 kind, +0x46 0, +0x2c the block, +0x10 SNAP_CTL)."""
    out = {}
    for j in range(NROW):
        r = table[ROW * j:ROW * (j + 1)]
        if r[0x44] == FREE or r[0x28] or r[0x46]:
            continue
        if struct.unpack_from("<I", r, 0x2C)[0] == block and r[0x10] == SNAP_CTL:
            out[j] = struct.unpack_from("<I", r, 0x34)[0]
    return out


# ---- recording G (a dump of TABLE .. SNAP_NOW; floor_peek dump 0x2818089c 0xea18) ---------------------------------------
DUMP_LEN = SNAP_NOW + 1 - TABLE


def load_dump(data):
    """A dump's bytes -> (table, recs, COUNT, the playing snapshot)."""
    assert len(data) == DUMP_LEN, len(data)
    return (bytearray(data[:ROW * NROW]), bytearray(data[REC0 - TABLE:REC0 - TABLE + SPAN]), data[COUNT - TABLE],
            data[SNAP_NOW - TABLE])


def used_rows(table):
    return {j for j in range(NROW) if table[ROW * j + 0x44] != FREE}


def replay(a, b):
    """What the stock's writers make of dump a, given what changed by dump b: the rows freed in b removed in row
    order (remove), the rows new in b appended in row order with the value b holds in a record not playing (append:
    the value of the moment, the same in all eight), then each entry b's playing record holds otherwise written there
    (update: a turn). -> (recs, n, the ops). Compare with b's lists (same_lists)."""
    ta, ra, n, _ = a
    tb, rb, nb, now = b
    r, ops = bytearray(ra), []
    for j in sorted(used_rows(ta) - used_rows(tb)):
        n = remove(r, n, j)
        ops.append(("remove", j))
    other = (now + 1) % NSNAP
    for j in sorted(used_rows(tb) - used_rows(ta)):
        e = entry(rb, nb, other, j)
        if e is not None:
            n = append(r, n, j, e[1], struct.unpack_from("<I", e, 2)[0])
            ops.append(("append", j))
    for i in range(n):
        o = entry_addr(now, i) - REC0
        e = entry(rb, nb, now, r[o])
        if e is not None and e[1:6] != bytes(r[o + 1:o + 6]):
            n = update(r, n, now, r[o], e[1], struct.unpack_from("<I", e, 2)[0])
            ops.append(("update", r[o]))
    return r, n, ops


def same_lists(r, n, rb, nb):
    """None when the counts and every record's first n entries (bytes 0..5) match, else the first difference."""
    if n != nb:
        return f"COUNT {n} vs {nb}"
    for k in range(NSNAP):
        for i in range(n):
            o = entry_addr(k, i) - REC0
            if r[o:o + 6] != rb[o:o + 6]:
                return f"snapshot {k + 1} index {i}: model {bytes(r[o:o + 6]).hex()} Floor {bytes(rb[o:o + 6]).hex()}"
    return None
