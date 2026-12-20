#!/usr/bin/env python3
"""Who in stock Floor 3.80.0 can touch which eMMC sectors (FIRMWARE_MAP.md, "What the stock firmware reaches").
Files only: no Floor, nothing sent anywhere. Reads Entry 0 of the stock .hxf and prints:

  1. every call of the sector read 0x1000504c / write 0x10005194, and the SD/MMC command indices the driver issues
     (no erase, trim or sanitize command: CMD35 / 36 / 38, or CMD6 writes other than bus width and timing)
  2. every sdStream open (0x28156c68 -> 0x1000446c) with its base sector, where it is a constant
  3. every rJFS volume (rjfs_init 0x2811268c, rjfs_init_buffered 0x281125ec) with base, total sectors, sectors a
     file and its end; and, for each, the smallest file index that would land in QUERY (rJFS does not check it)

  python emmc_users.py STOCK.hxf [--query 0x3c8100 0x3f0100]

The constants come from a straight-line scan back to the function start (moves, pc-relative loads, stores to the
stack); a value the scan can't settle prints as '?'. Short address notes only, no stock bytes are kept.
"""
import argparse
import os
import re
import struct
import sys
import zlib

import capstone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "floor"))
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import hxf  # noqa: E402
import hxf_ram  # noqa: E402
import l6ia  # noqa: E402

EMMC_READ, EMMC_WRITE, SEND_CMD = 0x1000504C, 0x10005194, 0x100046E8
STREAM_OPEN = 0x28156C68                    # veneer to sdStream open 0x1000446c(obj, buffer, log2 window, base)
RJFS_INIT, RJFS_INIT_BUF = 0x2811268C, 0x281125EC   # (fs, locks, nlocks, base, [sp] total, [sp+4] sectors a file)
SDMMC = 0x40004000
LAST_PART_END = 0x3B7607
MD = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
# Sites the straight-line scan can't settle, read by hand (FIRMWARE_MAP.md says where each base comes from)
BY_HAND = {
    0x280EA286: "factory object's base (+0x38): partition 12 0x12086d or 11 0x12090d (registrations 0x28105192 / 0x281052f2)",
    0x28111DCC: "rJFS internal: fs base + file x sectors a file (rjfs_open 0x28112040, no check of the file index)",
    0x28111EB6: "rJFS internal, as above", 0x28111F2C: "rJFS internal, as above",
    0x28113200: "updater: partition record's header sector (table 0x2811619c, via the object 0x28114110 fills)",
    0x28113360: "updater: partition record, as above", 0x28113B94: "updater: partition record, as above",
    0x28114004: "updater: partition record's data sector",
    0x28114CC8: "partition 4: 0x890d + byte offset / 512",
    0x28115832: "tables 0x2811641c / 0x28116438: 0x1cfbd or 0x890d", 0x28115844: "as above: 0x1cffe or 0x9110",
    0x280EA264: "factory registration 0x28105192: base 0x12086d, total 0xa0, spf 0x14 (partition 12)",
    0x280EA9A0: "factory registrations: partition 12 (above) or 0x12090d, total 0x80400, spf 0x1ff (partition 11)",
    0x280EA9CA: "as above",
    0x28105320: "base 0x1edc6, total 0x80400 (r8, literal at 0x28105374), spf 0x200",
}


def segments(path):
    raw = open(path, "rb").read()
    data = zlib.decompress([b for c, _, _, b in hxf._chunks(raw) if c == b"data"][0])
    e0 = [data[e["payload_off"]: e["payload_off"] + e["payload_len"]] for e in l6ia.parse(data)][0]
    return hxf_ram.app_segments(l6ia.swap32(e0))[0]


class Code:
    def __init__(self, segs):
        self.segs = segs

    def rd(self, a, n):
        for base, b in self.segs:
            if base <= a and a + n <= base + len(b):
                return b[a - base: a - base + n]
        return None

    def u32(self, a):
        b = self.rd(a, 4)
        return struct.unpack("<I", b)[0] if b else None

    def calls(self, targets):
        """Direct bl / b.w sites [(site, target)] (every halfword tried)."""
        out = []
        for base, b in self.segs:
            for i in range(0, len(b) - 3, 2):
                h1, h2 = struct.unpack_from("<HH", b, i)
                if (h1 & 0xF800) != 0xF000 or (h2 & 0xD000) not in (0xD000, 0x9000):
                    continue
                s = (h1 >> 10) & 1
                i1, i2 = 1 - (((h2 >> 13) & 1) ^ s), 1 - (((h2 >> 11) & 1) ^ s)
                off = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
                t = (base + i + 4 + (off - (1 << 25) if s else off)) & 0xFFFFFFFF
                if t in targets:
                    out.append((base + i, t))
        return sorted(out)

    def words(self, values):
        """Word-aligned places holding one of values (literal pools, tables)."""
        return [base + i for base, b in self.segs for i in range(0, len(b) - 3, 4)
                if struct.unpack_from("<I", b, i)[0] in values]

    def window(self, site, back=0xc0):
        """Straight-line instructions from the nearest push (or back bytes) to the call."""
        best = None
        for start in range(site - back, site, 2):
            ins = list(MD.disasm(self.rd(start, site + 4 - start) or b"", start))
            if not ins or ins[-1].address != site:
                continue
            for k in range(len(ins) - 1, -1, -1):
                if ins[k].mnemonic.startswith("push"):
                    return ins[k:]
            if best is None:
                best = ins
        return best or []

    def consts(self, site):
        """Registers and stack words [sp + n] holding constants at the call (None: not settled)."""
        reg, stk = {}, {}
        for i in self.window(site)[:-1]:
            m, ops = i.mnemonic.split(".")[0], i.op_str
            dst = ops.split(",")[0].strip()
            imm = re.search(r"#(-?0x[0-9a-f]+|-?\d+)\]?$", ops)
            if m in ("movs", "mov", "movw") and imm and "[" not in ops:
                reg[dst] = int(imm.group(1), 0) & 0xFFFFFFFF
            elif m in ("movs", "mov") and re.fullmatch(r"r\d+, (r\d+|sb|sl|fp|ip|r8|r9)", ops):
                reg[dst] = reg.get(ops.split(",")[1].strip())
            elif m == "ldr" and "[pc" in ops:
                reg[dst] = self.u32(((i.address + 4) & ~3) + int(imm.group(1), 0))
            elif m == "str" and re.search(r"\[sp(, #(0x[0-9a-f]+|\d+))?\]$", ops):
                o = re.search(r"#(0x[0-9a-f]+|\d+)\]$", ops)
                stk[int(o.group(1), 0) if o else 0] = reg.get(dst)
            elif m == "strd" and re.search(r"\[sp(, #(0x[0-9a-f]+|\d+))?\]$", ops):
                a, b = [x.strip() for x in ops.split(",")[:2]]
                o = re.search(r"#(0x[0-9a-f]+|\d+)\]$", ops)
                o = int(o.group(1), 0) if o else 0
                stk[o], stk[o + 4] = reg.get(a), reg.get(b)
            elif dst in reg and m not in ("str", "strb", "strh", "strd", "cmp", "cmn", "tst", "push", "bl", "blx",
                                          "b", "cbz", "cbnz"):
                reg[dst] = None             # anything else that writes the register
            if m in ("bl", "blx"):
                for r in ("r0", "r1", "r2", "r3", "ip"):
                    reg[r] = None
        return reg, stk


def h(v):
    return "?" if v is None else f"{v:#x}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hxf")
    ap.add_argument("--query", nargs=2, default=("0x3c8100", "0x3f0100"))
    a = ap.parse_args()
    lo, hi = (int(x, 0) for x in a.query)
    c = Code(segments(a.hxf))

    print("1. sector read / write callers")
    for site, t in c.calls({EMMC_READ, EMMC_WRITE}):
        print(f"   {site:#x} -> {'read' if t == EMMC_READ else 'write'}")
    ptrs = c.words({EMMC_READ | 1, EMMC_WRITE | 1, SEND_CMD | 1})
    print(f"   function-pointer words for read / write / send_cmd: {[hex(p) for p in ptrs] or 'none'}")
    print(f"   aligned words {SDMMC:#x}..+0x100 (controller registers) outside the driver: "
          f"{[hex(p) for p in c.words(set(range(SDMMC, SDMMC + 0x100, 4)))] or 'none'}")
    cmds = []
    for site, _ in c.calls({SEND_CMD}):
        v = None
        for i in c.window(site, 0x30)[:-1]:
            if i.op_str.startswith("r0, #"):
                v = int(i.op_str.split("#")[1], 0)
        cmds.append((site, v))
    print("   SD/MMC commands sent (index): " + ", ".join(f"{s:#x}:CMD{v & 0x3f}" if v is not None else f"{s:#x}:?"
                                                       for s, v in cmds))
    bad = [s for s, v in cmds if v is None or (v & 0x3F) in (32, 33, 35, 36, 38)]
    print(f"   erase-class commands (CMD32/33/35/36/38) or unsettled: {[hex(s) for s in bad] or 'none'}")

    print("2. sdStream opens (base sector)")
    for site, _ in c.calls({STREAM_OPEN}):
        reg, _ = c.consts(site)
        b = reg.get('r3')
        print(f"   {site:#x}  base {h(b)}" + (f"  by hand: {BY_HAND[site]}" if b is None and site in BY_HAND else ""))

    print(f"3. rJFS volumes; 'reach' = the smallest file index whose slot meets {lo:#x}..{hi:#x}")
    vols = []
    for site, t in c.calls({RJFS_INIT, RJFS_INIT_BUF}):
        reg, stk = c.consts(site)
        base, total, spf = reg.get("r3"), stk.get(0), stk.get(4)
        if None in (base, total, spf) or not spf:
            print(f"   {site:#x}  base {h(base)} total {h(total)} spf {h(spf)}  by hand: {BY_HAND.get(site, 'not settled')}")
            continue
        n, end = total // spf, base + total
        f = max(0, -(-(lo - base - spf + 1) // spf))
        vols.append((base, end))
        print(f"   {site:#x}  base {base:#x} total {total:#x} spf {spf:#x} -> {n} files, end {end:#x};"
              + (f" reach f >= {f}" + (" (inside)" if f < n else "") if base + f * spf < hi else " no file index meets it"))
    top = max(e for _, e in vols)
    print(f"   highest constant volume end {top:#x}; last partition end {LAST_PART_END:#x}")


if __name__ == "__main__":
    main()
