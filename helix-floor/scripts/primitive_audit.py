#!/usr/bin/env python3
"""Does a built Floor file still run stock's DSP code for every primitive that something uses?

  primitive_audit.py STOCK.hxf BUILD.hxf [BUILD.hxf ...]

Compares Entry 2 (the SHARC loader stream) of each build with stock: the primitive registry (290 rows of 8 words from
0x200000: id, init, .., process, ..) and the on-chip code each row's process word points at, up to the next row's. A
primitive is in use when a graph of Blob 0 names it or a model blob swaps it in (a tree row's word 1: no graph names
0x20f, and the ten wahs run it). Prints each used primitive whose row or code is not stock's, with its users; the rows a
build takes on purpose show too (NAM_DSP_OPT rewrites two dozen; compare with a build that has it to leave them out). Found by it or for it, 2026-12-25: Key Listen in 0x20f (the wahs), and
KeyTap's loader block one word too long, over the first instruction of 0x46f (16 delays)."""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "floor"))
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import graph_lib as gl  # noqa: E402
import l6ia  # noqa: E402
import model_blob as mb  # noqa: E402
import patch_amp as pa  # noqa: E402

REG, ROWS = 0x200000, 290


def load(path):
    data = pa.load_l6ia_from_any(path)[0]
    e = l6ia.parse(data)[2]                            # (Entry 2 is not byte-swapped, unlike the others)
    pm, dm = gl.ldr_view(gl.e2_words(data[e['payload_off']:e['payload_off'] + e['payload_len']]))
    rows = [[dm.get(REG + 8 * r + k) for k in range(8)] for r in range(ROWS)]
    e5 = pa.get_entry_swapped(data, 5)
    return pm, rows, list(struct.unpack('<%dI' % (len(e5) // 4), e5[:len(e5) // 4 * 4]))


def users(w, ids):
    """{id: (graphs that name it, model blobs that swap it in)}"""
    b0, out = gl.blob(w, 0), {i: (set(), set()) for i in ids}
    for c in range(b0[0xf]):
        for r in gl.table(b0, 0x600000 + c):
            if r[6] in out:
                out[r[6]][0].add(c)
    for k in range(1, w[2]):
        try:
            tree = mb.Blob.load(gl.blob(w, k)).tree
        except (AssertionError, IndexError):
            continue
        for t in tree:
            if t[1] in out:
                out[t[1]][1].add(k)
    return out


def main(stock, *builds):
    pm0, rows0, _ = load(stock)
    starts = sorted({r[5] for r in rows0 if r[5] in pm0})
    end = {a: b for a, b in zip(starts, starts[1:] + [max(pm0) + 1])}
    for path in builds:
        pm, rows, w = load(path)
        use = users(w, [r[0] for r in rows0])
        print(os.path.basename(path))
        bad = 0
        for r0, r in zip(rows0, rows):
            a = r0[5]
            code = [x for x in range(a, end[a]) if pm.get(x) != pm0.get(x)] if a in end else []
            g, s = use[r0[0]]
            if (r != r0 or code) and (g or s):
                bad += 1
                print(f"  {r0[0]:#x}: {'row ' if r != r0 else ''}"
                      f"{f'code {code[0]:#x}..{code[-1]:#x} ({len(code)} words, {code[0] - a} into {end[a] - a})' if code else ''}"
                      f"  graphs {len(g)}, models by swap {len(s)}")
        if not bad:
            print("  every used primitive: stock row, stock code")


if __name__ == "__main__":
    main(*sys.argv[1:])
