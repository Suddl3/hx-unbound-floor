#!/usr/bin/env python3
"""A model blob (Entry 5 blobs 1..) parsed into parts and written back in the stock layout.

Stock layout (all 862 stock 3.80.0 blobs): header (13 words) | value arrays {n, v1..vn} from word 13 |
node tree (b[2], b[3] entries of 4) | parameter map (b[6], b[7] words) | init records (b[10], b[11] of 4:
{path ref, pid, value ref, kind}) | relocation list (b[4], b[5] pairs {1, offset}: every map word and
init record that holds a ref) | sub list (b[8], b[9] pairs of refs). A ref is the blob offset of a value
array. Map-internal offsets are relative to the map, so the map moves as a block.

Blob.load(words) -> Blob; Blob.dump() -> words. Arrays found after the sub list (build 3's appended
Key values) are moved into the array region on dump, every ref following them.
`python3 model_blob.py <l6ia/hxf>` round-trips every blob (the self-test).
"""
import struct
import sys


class Blob:
    def __init__(self):
        self.head = []        # words 0..12 (offsets rewritten on dump)
        self.arrays = []      # [old offset, [values]] in order
        self.tree = []        # [slot, type, child_off, child_cnt]
        self.pm = []          # the parameter map, as is
        self.map_refs = []    # map-relative indices of words that hold refs (relocated)
        self.pins = []        # [path ref, pid, value ref, kind]
        self.reloc_other = [] # (tag, offset) relocations outside the map and pins (none in stock)
        self.sub = []         # [ref, ref]

    # ------------------------------------------------------------ parse
    @classmethod
    def load(cls, b):
        b = list(b)
        x = cls()
        tl, cnt, ini, nini, po, pl, sub, nsub, pin, npin = (b[2], b[3], b[4], b[5], b[6], b[7],
                                                             b[8], b[9], b[10], b[11])
        assert b[0] in (3, 4) and b[12] == 13
        assert tl + 4 * cnt == po and po + pl == pin and pin + 4 * npin == ini and ini + 2 * nini == sub
        x.head = b[:13]
        i = 13
        while i < tl:
            n = b[i]
            x.arrays.append([i, b[i + 1: i + 1 + n]])
            i += 1 + n
        assert i == tl, "value arrays do not end at the tree"
        x.tree = [b[tl + 4 * j: tl + 4 * j + 4] for j in range(cnt)]
        x.pm = b[po: po + pl]
        x.pins = [b[pin + 4 * j: pin + 4 * j + 4] for j in range(npin)]
        pin_offs = {pin + 4 * j for j in range(npin)}
        for j in range(nini):
            t, off = b[ini + 2 * j: ini + 2 * j + 2]
            assert t == 1
            if po <= off < po + pl:
                x.map_refs.append(off - po)
            elif off in pin_offs:
                pass
            else:
                raise AssertionError(f"relocation at {off} is in neither the map nor the init records")
        x.pin_relocs = sorted((off - pin) // 4 for t, off in (b[ini + 2 * j: ini + 2 * j + 2] for j in range(nini))
                              if off in pin_offs)
        x.reloc_order = [("m", off - po) if po <= off < po + pl else ("p", (off - pin) // 4)
                         for t, off in (b[ini + 2 * j: ini + 2 * j + 2] for j in range(nini))]
        x.sub = [b[sub + 2 * j: sub + 2 * j + 2] for j in range(nsub)]
        i = sub + 2 * nsub
        while i < len(b):                    # arrays after the sub list (build 3)
            n = b[i]
            assert n >= 1 and i + 1 + n <= len(b), f"tail word {i} is not an array"
            x.arrays.append([i, b[i + 1: i + 1 + n]])
            i += 1 + n
        known = {a[0] for a in x.arrays}
        for r in x.refs():
            assert r in known, f"ref {r} is not a value array"
        root_child = x.tree[0][2]
        assert x.tree[0][3] == 0 or tl <= root_child < po, "tree child offset"
        return x

    def refs(self):
        out = [r[0] for r in self.pins] + [r[2] for r in self.pins]
        out += [self.pm[k] for k in self.map_refs]
        out += [w for s in self.sub for w in s]
        return out

    # ------------------------------------------------------------ edit helpers
    def _new(self, values):
        off = -(len(self.arrays) + 1)        # a placeholder until dump
        self.arrays.append([off, list(values)])
        return off

    def array(self, values):
        """A path or sub-list ordinal: an existing array holding exactly values that no init record uses
        as its value (stock shares path / ordinal arrays, never with a value), else a new one."""
        vals = {r[2] for r in self.pins}
        for off, v in self.arrays:
            if v == list(values) and off not in vals and off in set(self.refs()):
                return off
        return self._new(values)

    def value_array(self, values):
        """An init record's value: always its own new array (stock: each used exactly once)."""
        return self._new(values)

    def value(self, ref):
        return next(v for off, v in self.arrays if off == ref)

    # ------------------------------------------------------------ write
    def dump(self):
        new_off, out_arr = {}, []
        i = 13
        used = set(self.refs())
        self.arrays = [a for a in self.arrays if a[0] in used]   # stock has no unused arrays
        for off, v in self.arrays:
            new_off[off] = i
            out_arr += [len(v)] + list(v)
            i += 1 + len(v)
        tl = i
        tree_shift = {}
        old_tl = self.head[2]
        tree = [list(t) for t in self.tree]
        for t in tree:                      # child offsets are blob offsets into the tree
            if t[3]:
                t[2] = tl + (t[2] - old_tl)
        po = tl + 4 * len(tree)
        pm = list(self.pm)
        for k in self.map_refs:
            pm[k] = new_off[pm[k]]
        pin = po + len(pm)
        pins = [[new_off[r[0]], r[1], new_off[r[2]], r[3]] for r in self.pins]
        ini = pin + 4 * len(pins)
        rel = []
        for kind, k in self.reloc_order:
            rel += [1, po + k] if kind == "m" else [1, pin + 4 * k]
        sub = ini + len(rel)
        subw = [new_off[w] for s in self.sub for w in s]
        h = list(self.head)
        h[2], h[3], h[4], h[5], h[6], h[7], h[8], h[9], h[10], h[11] = (
            tl, len(tree), ini, len(rel) // 2, po, len(pm), sub, len(self.sub), pin, len(pins))
        return h + out_arr + [w for t in tree for w in t] + pm + [w for r in pins for w in r] + rel + subw


def stock_rules(x):
    """The array rules every stock 3.80.0 blob keeps (build 7 broke the first: the unit then ignored every
    knob of the block). Returns a list of what is broken."""
    bad = []
    vals = [r[2] for r in x.pins]
    other = {r[0] for r in x.pins} | {x.pm[k] for k in x.map_refs} | {w for s in x.sub for w in s}
    if len(vals) != len(set(vals)):
        bad.append("an init record value array is used by more than one record")
    if set(vals) & other:
        bad.append(f"value arrays also used as a path or ordinal: {sorted(set(vals) & other)}")
    used = set(x.refs())
    if any(a[0] not in used for a in x.arrays):
        bad.append("an array nothing refers to")
    # map header word 23: how many sub-list members the map can address. In every stock blob it is at least
    # the highest ordinal a map path has (build 7/8 left it at 2 with ordinals 3, 4 in the map: the unit then
    # ignored every knob of the block)
    if len(x.pm) >= 24:
        v = {off: tuple(a) for off, a in x.arrays}
        ords = {v[a]: v[s][0] for a, s in x.sub}
        top = max([ords.get(v[x.pm[k]], 0) for k in x.map_refs] or [0])
        if x.pm[23] < top:
            bad.append(f"map word 23 = {x.pm[23]} is below the highest ordinal the map uses ({top})")
        # all 786 stock blobs whose sub-list paths are single members: word 23 == the sub-list count
        # (test 10D left it at 2 with 4 entries)
        if all(len(v[a]) == 1 for a, _ in x.sub) and x.pm[23] != len(x.sub):  # (pm[23] is also the table's length)
            bad.append(f"map word 23 = {x.pm[23]} is not the sub-list count {len(x.sub)}")
        # map word 10: the member table, 8 words per sub-list member (word 23 of them). The DSP's map setup
        # (VISA 0x17a95b) walks it and treats each entry's first word, if not 0, as a nested map to set up.
        # Stock (862 blobs): right after the E table, never overlapping anything else. Build 3 left the gate's
        # at 241 with room for 2; builds 7..10F made it 4 and ran it into the Key writer's data at 257.
        t, n = x.pm[10], x.pm[23]
        if t < 24 or t + 8 * n > len(x.pm):
            bad.append(f"map word 10's member table ({n} x 8 words at {t}) is outside the map")
        else:
            starts = set(x.map_refs) | {x.pm[x.pm[0] + 10 * j] for j in range(x.pm[18])}
            for a, ln in ((x.pm[0], 10 * x.pm[18]), (x.pm[4], 4 * x.pm[20]), (x.pm[6], 4 * x.pm[21]),
                          (x.pm[8], 4 * x.pm[22]), (x.pm[2], 6 * x.pm[19])):
                starts |= set(range(a, a + ln))
            hit = sorted(k for k in starts if t <= k < t + 8 * n)
            if hit:
                bad.append(f"map word 10's member table ({n} x 8 words at {t}) overlaps map data at {hit[:4]}")
    return bad


def semantic(x):
    """What a blob says, refs replaced by their values (layout-free)."""
    v = {off: tuple(a) for off, a in x.arrays}
    pm = list(x.pm)
    for k in x.map_refs:
        pm[k] = ("ref", v[pm[k]])
    tl = x.head[2]
    tree = [(t[0], t[1], (t[2] - tl) if t[3] else t[2], t[3]) for t in x.tree]
    return (x.head[0], x.head[1], tree, pm, sorted(x.map_refs),
            [(v[r[0]], r[1], v[r[2]], r[3]) for r in x.pins], x.reloc_order,
            [(v[a], v[b]) for a, b in x.sub])


def self_test(path):
    sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import patch_amp as pa
    import graph_lib as t2
    data, _ = pa.load_l6ia_from_any(path)
    e5 = pa.get_entry_swapped(data, 5)
    w = list(struct.unpack('<%dI' % (len(e5) // 4), e5))
    n = same = 0
    for k, (ln, off) in enumerate(t2.directory(w)):
        b = w[off: off + ln]
        if k == 0 or not b or b[0] not in (3, 4):
            continue
        n += 1
        try:
            x = Blob.load(b)
        except AssertionError as e:
            print(f"blob {k}: not in the stock layout, skipped ({e or b[:13]})")
            n -= 1
            continue
        bad = stock_rules(x)
        if bad:
            print(f"blob {k}: breaks the stock array rules: {bad}")
            n += 1                              # counts as a failure
        out = x.dump()
        y = Blob.load(out)
        assert semantic(x) == semantic(y), f"blob {k}: the rewrite means something else"
        if out == b:
            same += 1
        else:
            print(f"blob {k}: round trip differs (len {len(b)} -> {len(out)})")
    print(f"model_blob self-test: {same} of {n} blobs round-trip word for word")
    return same, n


if __name__ == "__main__":
    s, n = self_test(sys.argv[1])
    sys.exit(0 if s == n else 1)
