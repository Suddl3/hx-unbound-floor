"""NAM_DB_PACK=1: the model database (Entry 4) without the hole that adding models leaves in it.

Stock: a 40-byte header, the names at 0x200, the model table right after them (0x19c80), the group table (0x25948), the rest. A model we
add makes the names and the table longer than their places, so patch_amp.add_model_entry3 writes both anew at the end (from 0xcc400) and
leaves the old ones, which nothing reads any more: 153 KB of the partition's 1 MB. With 34 Sidechain blocks 3 KB were left.

Here the names go back to 0x200, where Line 6 has them, over the dead ones and into the dead table; what came after them moves up. The Floor
finds everything through the header's and the records' offsets, one seek and read at a time (open 0x10010a08, model record 0x10010abc, group
record 0x10010ca2, lists 0x10010c10 .. 0x10010e3c, names 0x10010f90, 0x10011070), and never compares two of them.

Runs last in stage_sidechain.apply: add_model_entry3 after it would write the names at the end again."""
import struct
import zlib

FRONT = 0x200                                          # the names' place in stock
HEAD, MODEL, GROUP, PARAM = 40, 56, 32, 32             # record sizes
MODEL_LISTS = ((0, 1, 12), (5, 9, GROUP), (6, 10, 20), (7, 11, PARAM), (8, 12, 28))   # a model record's (count, offset, bytes per item);
#                                                                                       (5, 9): its rows of the group table
GROUP_LIST = (5, 6, 4)                                 # a group record's


def header(e):
    return list(struct.unpack_from('<10I', e, 0))


def contents(e):
    """Everything the Floor can read in the database, without the offsets: (names, models, groups)."""
    h = header(e)
    assert h[2] == len(e) and zlib.crc32(bytes(e[h[3]:h[3] + h[5]])) & 0xffffffff == h[4], "the header"
    part = lambda rec, c, o, n: bytes(e[rec[o]: rec[o] + n * rec[c]])
    models, groups = [], []

    def group(at):                                     # (one offset in it: its list's)
        w = struct.unpack_from('<8I', e, at)
        return [x for j, x in enumerate(w) if j != GROUP_LIST[1]], part(w, *GROUP_LIST)
    for k in range(h[7]):
        w = struct.unpack_from('<14I', e, h[6] + MODEL * k)
        ps = [struct.unpack_from('<8I', e, w[11] + PARAM * j) for j in range(w[7])]
        models.append(([x for j, x in enumerate(w) if j not in [o for _, o, _ in MODEL_LISTS]],
                       [part(w, *x) for x in MODEL_LISTS if x[1] not in (9, 11)], [group(w[9] + GROUP * j) for j in range(w[5])],
                       [(p[0], p[2:], part(p, 0, 1, 12)) for p in ps]))
    for k in range(h[9]):
        groups.append(group(h[8] + GROUP * k))
    return bytes(e[h[3]:h[3] + h[5]]), models, groups


def pack(e4):
    """Entry 4 with the names at FRONT and what followed them moved up; the same bytes back where nothing was added."""
    e, h = bytearray(e4), header(e4)
    names, size, table, groups = h[3], h[5], h[6], h[8]
    if names == FRONT:
        return bytes(e4)
    assert FRONT < groups < names < names + size <= table < len(e4), "not add_model_entry3's layout"
    assert FRONT + size <= groups, f"the names ({size:#x} bytes) do not fit between {FRONT:#x} and the group table {groups:#x}"
    up = table - names
    new = lambda o: o - up if o >= table else o
    ok = lambda o, n: groups <= o and (o + n <= names or o >= table)       # nothing lives in the hole or among the names

    def move(at, n):
        """The offset stored at `at`, of a list of n bytes."""
        o, = struct.unpack_from('<I', e4, at)
        assert ok(o, n) or not n, f"the list at {o:#x} (named at {at:#x}) lies in the part that goes"
        struct.pack_into('<I', e, at, new(o))
        return o
    done = set()
    for k in range(h[7]):
        rec = table + MODEL * k
        w = struct.unpack_from('<14I', e4, rec)
        for c, o, n in MODEL_LISTS:
            move(rec + 4 * o, n * w[c])
        for at in range(w[11], w[11] + PARAM * w[7], PARAM):
            assert at not in done, "two models share a knob's record"
            done.add(at)
            move(at + 4, 12 * struct.unpack_from('<I', e4, at)[0])
    for k in range(h[9]):
        rec = groups + GROUP * k
        c, o, n = GROUP_LIST
        move(rec + 4 * o, n * struct.unpack_from('<I', e4, rec + 4 * c)[0])
    out = bytearray(e[:names]) + e[table:]
    out[FRONT:groups] = bytes(e4[names:names + size]).ljust(groups - FRONT, b'\0')
    h[2], h[3], h[6] = len(out), FRONT, table - up
    struct.pack_into('<10I', out, 0, *h)
    out = bytes(out)
    assert contents(out) == contents(e4), "the packed database reads differently"
    return out
