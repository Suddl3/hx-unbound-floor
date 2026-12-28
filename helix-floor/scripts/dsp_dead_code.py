#!/usr/bin/env python3
"""On-chip DSP code (Entry 2, 48-bit) that nothing in a stock Helix file reaches: room for our own DSP code.

  dsp_dead_code.py STOCK.hxf [BUILD.hxf ...]      the builds: how many words of each stretch they changed

Roots: the interrupt vectors (FINAL_INIT), the primitive registry's rows but the ones no graph, model blob or Entry 6 / 7 uses, every
32-bit data word, and every constant, jump and call of the 48-bit, on-chip VISA and DDR2 VISA code (loader tags 5, 3, 10),
with the C compiler's CJUMP (0x1804 / 0x1844; without it 336 live words looked dead). VISA code is read at every parcel, so data can only
add roots, never hide one. From the roots: straight on, branches, loop ends, delay slots."""
import os, struct, sys
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, p) for p in ("helix-floor/scripts", "helix-floor/floor", "tools", "tools/sharc")]
import graph_lib as gl, l6ia, patch_amp as pa, primitive_audit as A   # noqa: E402
LO, HI = 0x8c000, 0x90000
sx = lambda v, b: v - (1 << b) if v >> (b - 1) & 1 else v


def isa_edges(a, w):
    op, hi16 = w >> 40, w >> 32
    if op == 0x06 or hi16 == 0x1804: return [w & 0xFFFFFF]
    if op == 0x07 or hi16 == 0x1844: return [a + sx(w & 0xFFFFFF, 24)]
    if op in (0x0C, 0x0D, 0x0E): return [a + sx(w & 0xFFFFFF, 24)]
    if op == 0x09 or w >> 45 == 7: return [a + sx(w >> 27 & 0x3F, 6)]
    return []


def flow(a, w):
    """(targets, goes on to a + 1, delay slots)"""
    op, true = w >> 40, w >> 33 & 31 == 31
    if op in (0x06, 0x07): return isa_edges(a, w), not true or bool(w >> 39 & 1), w >> 26 & 1
    if op in (0x08, 0x09): return isa_edges(a, w), not true or bool(w >> 39 & 1), w >> 26 & 1
    if op in (0x0A, 0x0B): return [], not true, w >> 26 & 1
    return isa_edges(a, w), True, 0


def program(path):
    data = pa.load_l6ia_from_any(path)[0]
    e = l6ia.parse(data)[2]
    w = gl.e2_words(data[e['payload_off']:e['payload_off'] + e['payload_len']])
    return data, w


def roots(data, w, dead_ids):
    pm, dm = gl.ldr_view(w)
    bl, fin = gl.ldr_blocks(w)
    out = {}
    add = lambda t, why: LO <= t < HI and out.setdefault(t, []).append(why)
    raw = struct.pack('<384I', *w[fin + 3:fin + 387])
    for k in range(256):
        for t in isa_edges(LO + k, int.from_bytes(raw[6 * k:6 * k + 6], 'little')): add(t, f"vector {k:#x}")
    dead = {0x200005 + 8 * r for r in range(290) if dm.get(0x200000 + 8 * r) in dead_ids}
    for a, v in dm.items():
        if a not in dead: add(v, f"word {a:#x}")
    for a, x in pm.items(): add(x & 0xFFFFFFFF, f"const {a:#x}")
    for i, tag, cnt, addr in bl:
        if tag not in (3, 10): continue
        n = (cnt + 1) // 2 if tag == 3 else cnt
        ws = w[i + 3:i + 3 + n]
        for hl in (0, 1):                              # both orders of the halves
            p = [h for v in ws for h in ((v >> 16, v & 0xFFFF) if hl else (v & 0xFFFF, v >> 16))]
            for j in range(len(p) - 1):
                if p[j] & 0xFBFF == 8: add(0x80000 | p[j + 1], f"tag {tag} {addr:#x}+{j:#x}")      # any instruction's or word's halves
                if p[j] & 0xFF == 8 and j and p[j - 1] >> 8 in (6, 0x18): add(0x80000 | p[j + 1], f"tag {tag} jump {addr:#x}+{j:#x}")
    return pm, dm, out


def reach(pm, start):
    seen, todo = set(), [a for a in start if a in pm]
    while todo:
        a = todo.pop()
        while a in pm and a not in seen:
            seen.add(a)
            to, on, db = flow(a, pm[a])
            todo += [t for t in to if t in pm]
            if db:
                for k in (1, 2):
                    if a + k in pm: seen.add(a + k); todo += [t for t in isa_edges(a + k, pm[a + k]) if t in pm]
                if on: a += 2
            if not on: break
            a += 1
    return seen


def runs(addrs):
    out = []
    for a in sorted(addrs):
        if out and out[-1][1] == a: out[-1][1] = a + 1
        else: out.append([a, a + 1])
    return out


def unreached(stock):
    """-> (the on-chip words nothing reaches, all of them, the roots, the registry's rows, the unused primitives with code there)"""
    data, w = program(stock)
    pm, dm = gl.ldr_view(w)
    rows = [[dm.get(0x200000 + 8 * r + k) for k in range(8)] for r in range(290)]
    b0w = list(struct.unpack('<%dI' % (len(pa.get_entry_swapped(data, 5)) // 4), pa.get_entry_swapped(data, 5)[:len(pa.get_entry_swapped(data, 5)) // 4 * 4]))
    use = A.users(b0w, [r[0] for r in rows])
    import stage_sidechain as sc
    dead_ids = {r[0] for r in rows if r[5] in pm and not any(use[r[0]]) and not sc.other_graph_users(data, (r[0],))}
    pm, dm, rt = roots(data, w, dead_ids)
    return set(pm) - reach(pm, rt), pm, rt, rows, dead_ids


def main(stock, *builds):
    dead, pm, rt, rows, dead_ids = unreached(stock)
    print("unused primitives with on-chip code:", " ".join(sorted(hex(x) for x in dead_ids)))
    print(f"{len(pm)} on-chip words, {len(rt)} roots, {len(dead)} never reached; stretches of 10 and more:")
    others = [(os.path.basename(b), gl.ldr_view(program(b)[1])[0]) for b in builds]
    for lo, hi in runs(dead):
        if hi - lo >= 10:
            print(f"  {lo:#x}..{hi:#x} {hi - lo:4}", " ".join(f"{r[0]:#x}'s row" for r in rows if r[5] and lo <= r[5] < hi),
                  " ".join(f"[{n}: {sum(p.get(a) != pm[a] for a in range(lo, hi))} changed]" for n, p in others))


if __name__ == "__main__":
    main(*sys.argv[1:])
