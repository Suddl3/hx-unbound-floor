#!/usr/bin/env python3
"""Shared readers for the DSP graph library (Entry 5), parameter maps and the SHARC loader stream (Entry 2).

Neutral helpers: no stage depends on another stage for them (the Sidechain stage must not need the Headphones
Monitor's). Ported from helix-floor-nam-lite (stage_phones_ret34b / stage_phones_menu / stage_gate_key2 /
stage_bus_peek), behaviour unchanged.

Entry 5: header words [.., .., blob count, directory offset, Blob 0 offset, total words]; directory = (length,
offset) pairs. Blob 0: word 0xf = composite count, word 0x10 = the composite table (7 words each:
[ports, w1, member count, member table, w4, w5, w6]); a member record is 20 words: [0] index, [1] connection
count field (records = value >> 1), [2] connection list, [4] kind (0 = primitive), [5] index, [6] primitive or
composite id, [7]/[8] input count/list, [9]/[10] output count/list, [11]/[12] init pairs/list, [13..19] memory
(DM, PM, ...).
"""
import struct


# ---------------------------------------------------------------- Entry 5
def directory(w):
    d, nb = w[3], w[2]
    return [(w[d + 2 * k], w[d + 2 * k + 1]) for k in range(nb)]


def blob(w, k):
    ln, off = directory(w)[k]
    return list(w[off: off + ln])


def replace_blob(w, k, words):
    """Entry 5 words with blob k replaced in place; later blobs move by the length difference."""
    d, nb = w[3], w[2]
    ln, off = w[d + 2 * k], w[d + 2 * k + 1]
    assert not (off < d < off + ln), "the directory is inside the blob"
    delta = len(words) - ln
    out = w[:off] + list(words) + w[off + ln:]
    for h in (3, 4):                                 # header: directory offset, Blob 0 offset
        if w[h] > off:
            out[h] = w[h] + delta
    nd = out[3]                                      # (the directory itself may have moved)
    out[nd + 2 * k] = len(words)
    for j in range(nb):
        if j != k and w[d + 2 * j + 1] > off:
            out[nd + 2 * j + 1] = w[d + 2 * j + 1] + delta
    out[5] = len(out)
    assert directory(out)[0][1] == out[4], "Blob 0's offset and the header disagree"
    return out


def header(b0, comp):
    o = b0[0x10] + 7 * (comp - 0x600000)
    return o, list(b0[o: o + 7])


def table(b0, comp):
    _, h = header(b0, comp)
    return [list(b0[h[3] + 20 * m: h[3] + 20 * m + 20]) for m in range(h[2])]


def init_list(b0, r):
    return list(b0[r[12]: r[12] + 2 * r[11]])


def conns(b0, r):
    return [list(b0[r[2] + 3 * k: r[2] + 3 * k + 3]) for k in range(r[1] // 2)]


def io(b0, r, k):
    """A member's input (k = 7) or output (k = 9) buffer list."""
    return [b0[r[k + 1] + j] for j in range(r[k])]


def users_of(b0, ids):
    """(composite, member) of every primitive member, anywhere in Blob 0, whose type is in ids."""
    out = []
    for comp in range(0x600000, 0x600000 + b0[0xf]):
        try:
            t = table(b0, comp)
        except IndexError:
            continue
        out += [(comp, k) for k, m in enumerate(t) if m[4] == 0 and m[6] in ids]
    return out


# ---------------------------------------------------------------- parameter maps
def pmap_sizes(pm):
    """hxtra patch_comp.pmap_sizes: the size words (header 12..17) as the tables give them."""
    a = pm[0]
    nA, _, nC, nD, nE, _ = pm[18:24]
    nodes = [pm[a + 10 * k: a + 10 * k + 10] for k in range(nA)]
    inputs = sum(n[8] for n in nodes)
    return [sum(n[5] for n in nodes), nA, nD + sum(n[4] for n in nodes) + inputs, nC + nD + inputs, nD, nE]


def map_tables(pm):
    a, c = pm[0], pm[4]
    nodes = [list(pm[a + 10 * k: a + 10 * k + 10]) for k in range(pm[18])]
    edges = [list(pm[c + 4 * k: c + 4 * k + 4]) for k in range(pm[20])]
    return nodes, edges


def member_table(pm, n):
    """Map word 23 = n and a fresh member table (word 10, n x 8 zero words) at the map's end, right after the E
    table as in every stock blob. The DSP's map setup (VISA 0x17a95b) walks word 23 entries of 8 words from word
    10 and sets up any entry whose first word is not 0 as a nested map (nam-lite builds 7..10F ran it into map
    data and the unit ignored every knob of the block; build 11 fixed it this way)."""
    old, k = pm[10], pm[23]
    assert all(v == 0 for v in pm[old: old + 8 * k]), "the old member table is not empty"
    pm[23] = n
    pm[10] = len(pm)
    pm += [0] * (8 * n)


# ---------------------------------------------------------------- Entry 2 (the SHARC loader stream)
NW3 = 0xE0000
ENTRY_TAGS_NW = {5: lambda c: ((c + 1) & ~1) * 3 // 2, 4: lambda c: c, 3: lambda c: (c + 1) // 2,
                 6: lambda c: c * 2, 0: lambda c: 384, 10: lambda c: c, 9: lambda c: c}


def ldr_blocks(w):
    """[(word index, tag, count, addr)] up to FINAL_INIT, and FINAL_INIT's index."""
    out, i = [], 384
    while i + 3 <= len(w):
        tag, cnt, addr = w[i:i + 3]
        if tag == 0:
            return out, i
        out.append((i, tag, cnt, addr))
        i += 3 + ENTRY_TAGS_NW.get(tag, lambda c: 0)(cnt)
    raise AssertionError("no FINAL_INIT")


def ldr_view(w):
    """The PM (48-bit) and DM words the stream leaves (later blocks win)."""
    pm, dm = {}, {}
    bl, _ = ldr_blocks(w)
    for i, tag, cnt, addr in bl:
        body = w[i + 3: i + 3 + ENTRY_TAGS_NW.get(tag, lambda c: 0)(cnt)]
        if tag == 5:
            raw = struct.pack('<%dI' % len(body), *body)
            for k in range(cnt):
                pm[addr + k] = int.from_bytes(raw[6 * k: 6 * k + 6], 'little')
        elif tag == 4:
            for k in range(cnt):
                dm[addr + k] = body[k]
        elif tag == 1:
            for k in range(cnt):
                dm[addr + k] = 0
    return pm, dm


def ldr_put(w, blocks):
    """The stream w with the loader blocks `blocks` (tags 4 and 5, as pack_init_l32 / l48 make them) written in place: each word
    into the block that last loads its address, as dsp_opt_port does. A block with an address nothing loads goes before
    FINAL_INIT instead. The memory the stream leaves is the same as with every block appended (checked)."""
    bl, fin = ldr_blocks(w)
    home = {}                                            # (is PM, address) -> (tag, its block's word index, place in it)
    for i, tag, cnt, addr in bl:
        if tag in (4, 5):
            for k in range(cnt):
                home[tag == 5, addr + k] = (tag, i, k)
        elif tag == 1:
            for k in range(cnt):
                home[False, addr + k] = (1, i, k)
    out, rest, i = list(w), [], 0
    while i < len(blocks):
        tag, cnt, addr = blocks[i:i + 3]
        n = {4: cnt, 5: (cnt + 1 & ~1) * 3 // 2}[tag]
        body = blocks[i + 3:i + 3 + n]
        if all(home.get((tag == 5, addr + k), (0,))[0] == tag for k in range(cnt)):
            raw = struct.pack('<%dI' % n, *body)
            for k in range(cnt):
                _, at, place = home[tag == 5, addr + k]
                if tag == 4:
                    out[at + 3 + place] = body[k]
                else:                                    # 48-bit words, three 16-bit halves each
                    for j in range(3):
                        h = struct.unpack_from('<H', raw, 6 * k + 2 * j)[0]
                        q, r = divmod(3 * place + j, 2)
                        old = out[at + 3 + q]
                        out[at + 3 + q] = old & 0xffff | h << 16 if r else old & 0xffff0000 | h
        else:
            rest += blocks[i:i + 3 + n]
        i += 3 + n
    out = out[:fin] + rest + out[fin:]
    assert ldr_view(out) == ldr_view(w[:fin] + blocks + w[fin:]), "the blocks written in place load something else"
    return out


def e2_words(e2):
    return list(struct.unpack('<%dI' % (len(e2) // 4), e2))
