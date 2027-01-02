"""RAM trial of the NAM amp list (amp_list.py) on a Floor that runs a build with the store and Look A (the all-in-one
SMNLFIV build): nothing is installed, a restart undoes all of it. Dry run by default: without --go it opens no
connection and prints the reads it would make and the writes it would do.

  amp_list_live.py plan  IMAGE.hxf          (default) the plan for this image, no connection
  amp_list_live.py state IMAGE.hxf --go     the reads only: is the unit running this image, the folder, the store
  amp_list_live.py on    IMAGE.hxf --go     the reads, then the module, the list, the assign hook, Look A's pictures
  amp_list_live.py off   IMAGE.hxf --go     the folder, the assign hook and Look A's calls as they were

IMAGE.hxf is the image on the unit (its .live.json beside it, or HX_LIVE_JSON). The image's own Entry 0 is checked
with amp_list.apply_e0 (stock bytes, the folder, its anchors, the boot stub, Look A's far part) before anything.

Where it goes (not where the build puts it: the build's tables' hole is local SRAM, which floor_peek cannot read
back): the module at TBASE and the list at TITEMS, in the unused copy of the DSP program in SDRAM (FIRMWARE_MAP
e2-copy, below the bridge port's 0x28078000); the two Look A veneers at amp_list.AL_VENEER. The module's al_data:
the list, the build's folder and anchors, no init to chain (0), the assign stub's current target, stored_picture.

Reads first (floor_peek): what is on the unit (clean; this trial on; an earlier version's trial on, e.g. the first
one of 2026-12-16, which a restart has not undone; or a trial's leftovers with every hook off); the bytes the image
has at the assign stub, the folder's items and Look A's four sites; the trial's ranges as the image has them (the
unused DSP copy), or a trial's leftovers there; the veneer range and the 1 KB from it on never written (power-up
pattern, some bits flipped), or a trial's veneers left; the folder words the build's (the array, count 5); the store
ready (FN6C, TREADY 1); the home view shown and the model list hidden. `on` writes only from clean or leftovers:
with a trial on, `off` first. Any other answer: nothing is written.

Writes (floor_poke; HX Edit closed, or through the link bridge): the module (bulk), read back; the veneers (32 B),
read back; a call of al_fillnow in the editor's task (it checks the store, the home view and the folder again and
writes NAMES and the list once: the items, the pointer, the count last), read back; the assign stub's word
(patch_atomic), read back; Look A's four sites (patch_atomic, word aligned: the two stored_picture calls, row_name's
first word, the preview's name), read back. `off` writes only when this trial or an earlier version's is on (its
module at TBASE, its hooks in): the count, the pointer, the stub's word and every Look A site not as the image has
it, each read back.

The fill runs in the editor's task, not the UI tick the build uses: the UI task may be painting the browser then. A
reader that took the old count (5) and the new pointer reads five whole entries; the items are written before the
pointer. Keep the unit on the home screen with the browser closed while `on` and `off` run (row_name runs only while
the model list is drawn).
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import amp_list as al  # noqa: E402
import nam_store as NS  # noqa: E402

TBASE, TITEMS = 0x28060000, 0x28061400          # the trial's module and list (e2-copy, clear of the tables and bridge)
TNAMES, TEND = 0x28062D00, 0x28063D00           # its NAMES (133 x 26 B), and the end of what it may use
MARK = b"nam_alist\0Capture "                    # in every version of the module (al_lname, al_cap)
SITE_NAMES = {**{site + 4: f"Look A {what} picture call" for site, what in zip(al.PIC_SITES, ("grid", "name"))},
              al.ROW_SITE: "Look A row_name entry", al.PNAME_SITE: "Look A preview name"}
FREE_AROUND = 1024                              # the bytes from AL_VENEER on that must look never written


def never_written(b):
    """RAM nobody wrote since power-up: 0x55 / 0xaa (or zeros) with some bits flipped (a Floor, 2026-12-16: about 3 %
    of them, all over the free range); anything written differs in about half."""
    ones = [bin(x).count("1") for x in range(256)]
    return any(sum(ones[x ^ p] for x in b) * 10 <= len(b) * 8 for p in (0x55, 0xAA, 0))


def items_static(b):
    """The folder's items without what the firmware's own pass writes while it runs (+0x28, the word +0x2c)."""
    b = bytearray(b)
    for i in range(0, len(b), al.ISIZE):
        b[i + 0x28] = 0
        b[i + 0x2C:i + 0x30] = bytes(4)
    return bytes(b)
HOME_VIEW, MODELS_NODE = 0x2818C21C, 0x28175358
SB, TREADY_OFF, MAGIC = 0x29FC0000, 0x5C, 0x43364E46
TITLE, NCAP = 0x29FF6000, 128


class Plan:
    """What the trial reads and writes for an image, worked out offline."""
    def __init__(self, hxf):
        import stage_main as sm
        data, _ = sm.pa.load_l6ia_from_any(hxf)
        self.e0 = sm.pa.get_entry_swapped(data, 0)
        self.hxf_md5 = hashlib.md5(open(hxf, "rb").read()).hexdigest()
        new, info, log = al.apply_e0(self.e0)                  # every check the build makes, on this image
        al.verify_e0(new, self.e0, info)
        self.info, self.log = info, log
        self.im = sm.Image(self.e0)
        code, syms = al.load()
        self.syms = syms
        assert info["far"], "the image has no Look A"
        self.module = al.with_data(code, syms, TBASE, TITEMS, info["folder"], info["ntypes"], 0, info["oldassign"],
                                   al.SPIC | 1, info["anchors"], TNAMES)
        assert TBASE + len(self.module) <= TITEMS and TITEMS + al.MAXE * al.ISIZE <= TNAMES
        assert TNAMES + al.MAXE * (al.ROOM + 1) <= TEND <= 0x28078000
        self.veneers = al.veneers(TBASE, syms)
        blob = al.look_blob(self.im)
        q = [q for a, _, q in blob[1] if a == al.FAR_AT][0]
        self.far = lambda va, n: bytes(self.im.b[q + va - al.FAR_AT:q + va - al.FAR_AT + n])
        # Look A's sites, as word-aligned writes: (what, address, the image's bytes, the trial's)
        self.sites = []
        for site, (was, new) in al.far_patches(TBASE, syms).items():
            a = site & ~3
            n = 8 if site % 4 else 4
            old = self.far(a, n)
            o = site - a
            assert old[o:o + 4] == was
            self.sites.append((SITE_NAMES[site], a, old, old[:o] + new + old[o + 4:]))
        self.stub_old = self.im.rd(al.ASSIGN_WORD, 4)
        assert self.stub_old == struct.pack("<I", info["oldassign"]) and self.im.rd(al.ASSIGN_STUB, 4) == al.TRAMP
        self.stub_new = struct.pack("<I", (TBASE + syms["al_assign"]) | 1)
        f = info["folder"]
        self.same = [("assign stub", al.ASSIGN_STUB, self.im.rd(al.ASSIGN_STUB, 8)),
                     ("the folder's items (anchors)", f, self.im.rd(f, 6 * al.ISIZE))] + \
                    [(what, a, old) for what, a, old, _ in self.sites]
        self.ranges = [("trial module range (unused DSP copy)", TBASE, self.im.rd(TBASE, TITEMS - TBASE)),
                       ("trial list range (unused DSP copy)", TITEMS, self.im.rd(TITEMS, TEND - TITEMS))]
        self.writes = [("module", TBASE, self.module), ("veneers", al.AL_VENEER, self.veneers),
                       ("call al_fillnow", TBASE + syms["al_fillnow"], None),
                       ("assign stub word", al.ASSIGN_WORD, self.stub_new)] + \
                      [(what, a, new) for what, a, _, new in self.sites]

    def print(self):
        print("\n".join(self.log))
        print(f"image md5 {self.hxf_md5}")
        print("READS (floor_peek):")
        print(f"  {TBASE:#010x} {TEND - TBASE:5d} B  the trial's ranges: the image's bytes, or a trial's left there"
              " (any version: its module holds \"nam_alist\\0Capture \") with every hook off")
        for what, a, b in self.same:
            print(f"  {a:#010x} {len(b):5d} B  {what}: as the image")
        print(f"  {al.AL_VENEER:#010x}  {FREE_AROUND} B  veneer range: never written (power-up pattern), or a trial's "
              f"veneers ({al.VENEER_SIZE} B now, 16 B the first trial's), the rest never written")
        print(f"  {al.FOLDER_PTR:#010x}, {al.FOLDER_CNT:#x}: the folder's words = {self.info['folder']:#x}, "
              f"{self.info['ntypes']}")
        print(f"  {SB:#x} FN6C, TREADY 1; {HOME_VIEW:#x} = 1; {MODELS_NODE:#x} bit 0 clear; the name cache "
              f"{TITLE:#x} (8 KB, printed as the list it makes)")
        print("  state: clean / this trial on / an earlier trial on / a trial's leftovers (hooks off)")
        print("WRITES (floor_poke), each read back:")
        for what, a, b in self.writes:
            print(f"  {a:#010x} {what}" + (f": {len(b)} B {b.hex() if len(b) <= 16 else ''}" if b else ""))


def preview(title):
    """The name cache's bytes -> the list al_fill makes [(number, pid, name)] (host side, the same rule)."""
    out = []
    for n in range(1, NCAP + 1):
        e = title[64 * (n - 1):64 * n]
        w, = struct.unpack_from("<I", e)
        if w >> 24 != 0x4E:
            return None
        state, kind, cls = w & 3, (w >> 2) & 3, (w >> 4) & 3
        if state not in (1, 3):
            continue
        lites = e[NS.TITLE_MASK] & 0xE
        vers = {0: lites or e[NS.TITLE_MASK] & 0x10, 1: lites | 2 << cls if cls < 3 else 0, 2: 0 if cls else 0x10}.get(kind, 0)
        pid = al.VERS_PIDS[vers.bit_length() - 1]       # the smallest of its versions (only a Full: not in the trial's list)
        if not vers or len(out) >= al.MAXN - 5:
            continue
        name = e[4:].split(b"\0")[0].decode("latin-1") if state == 1 else ""
        out.append((n, pid, al.cut_name(name) if name else f"Capture {n}"))
    return out


def trial_module(rd):
    """A trial's module (any version) at TBASE?"""
    return MARK in rd(TBASE, TITEMS - TBASE)


def trial_veneers(v):
    """8-byte `ldr.w pc` veneers into the trial's module, as any version writes them."""
    return len(v) % 8 == 0 and all(v[i:i + 4] == al.TRAMP and TBASE <= struct.unpack_from("<I", v, i + 4)[0] < TITEMS
                                   for i in range(0, len(v), 8))


def state(plan, rd):
    """-> (what is on the unit, lines): "clean", "this" (this trial on), "earlier" (another version's on: its hooks
    in), "leftovers" (a trial's module and list left, every hook off), "other" (bytes no trial writes)."""
    w = rd(al.ASSIGN_WORD, 4)
    ptr = struct.unpack("<I", rd(al.FOLDER_PTR, 4))[0]
    sites = [rd(a, len(old)) for _, a, old, _ in plan.sites]
    module = trial_module(rd)
    mine = module and rd(TBASE, plan.syms["al_data"]) == plan.module[:plan.syms["al_data"]]
    hooked = w != plan.stub_old or ptr == TITEMS or any(g != old for g, (_, _, old, _) in zip(sites, plan.sites))
    stub_ours = w in (plan.stub_new,) or TBASE <= struct.unpack("<I", w)[0] < TITEMS
    lines = [f"assign word {w.hex()}, folder pointer {ptr:#x}, Look A sites "
             f"{['image' if g == old else 'trial' if g == new else 'other' for g, (_, _, old, new) in zip(sites, plan.sites)]}"
             f", a trial's module at {TBASE:#x}: {'this one' if mine else 'another version' if module else 'none'}"]
    if not hooked:
        st = "leftovers" if module else "clean"
    elif mine and w in (plan.stub_new, plan.stub_old) and all(g in (old, new) for g, (_, _, old, new) in
                                                               zip(sites, plan.sites)):
        st = "this"
    elif module and (stub_ours or w == plan.stub_old) and ptr in (TITEMS, plan.info["folder"]):
        st = "earlier"
    else:
        st = "other"
    lines.append(f"state: {st}")
    return st, lines


def reads(plan, rd):
    """The checks before any write; rd(addr, n) -> bytes. -> (ok, lines)."""
    st, lines = state(plan, rd)
    ok = st in ("clean", "leftovers")
    if st in ("this", "earlier"):
        lines.append("a trial is on: `off` first (or a restart)")
    for what, a, b in plan.same:
        got = rd(a, len(b))
        good = got == b or a == plan.info["folder"] and items_static(got) == items_static(b)
        ok &= good
        lines.append(f"{'ok ' if good else 'BAD'} {what} at {a:#x}")
    for what, a, b in plan.ranges:
        got = rd(a, len(b))
        good = got == b or st == "leftovers"
        ok &= good
        lines.append(f"{'ok ' if good else 'BAD'} {what} at {a:#x}" + (" (a trial's, left)" if got != b and good else ""))
    around = rd(al.AL_VENEER, FREE_AROUND)
    k = al.VENEER_SIZE
    v = around[:k]
    left = next((n for n in (k, 16) if trial_veneers(around[:n]) and never_written(around[n:])), 0)
    good = never_written(around[k:]) and never_written(v) or bool(left) and st == "leftovers"
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} veneer range {v.hex()}" + (f" (a trial's, {left} B)" if left else ""))
    ptr, cnt = struct.unpack("<I", rd(al.FOLDER_PTR, 4))[0], struct.unpack("<I", rd(al.FOLDER_CNT, 4))[0]
    good = (ptr, cnt) == (plan.info["folder"], plan.info["ntypes"])
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} folder words {ptr:#x}, {cnt}")
    magic, tready = struct.unpack("<I", rd(SB, 4))[0], struct.unpack("<I", rd(SB + TREADY_OFF, 4))[0]
    home, models = struct.unpack("<I", rd(HOME_VIEW, 4))[0], struct.unpack("<I", rd(MODELS_NODE, 4))[0]
    good = magic == MAGIC and tready == 1 and home == 1 and not models & 1
    ok &= good
    lines.append(f"{'ok ' if good else 'BAD'} store {magic:#x} ready {tready}, home view {home}, model list {models & 1}")
    pv = preview(rd(TITLE, 64 * NCAP))
    lines.append(f"the list it would make: {pv}")
    ok &= pv is not None
    return ok, lines


def on(plan, rd, poke):
    """The writes, each read back. -> lines."""
    out = []

    def check(a, b, what):
        got = rd(a, len(b))
        assert got == b, f"{what} at {a:#x}: read back {got.hex()}"
        out.append(f"written {what} at {a:#x} ({len(b)} B)")
    poke.write_bulk(TBASE, plan.module)
    check(TBASE, plan.module, "module")
    poke.write_bulk(al.AL_VENEER, plan.veneers)
    check(al.AL_VENEER, plan.veneers, "veneers")
    poke.call(TBASE + plan.syms["al_fillnow"])
    st = struct.unpack("<I", rd(TBASE + plan.syms["al_data"] + al.D["STATE"], 4))[0]
    ptr, cnt = struct.unpack("<I", rd(al.FOLDER_PTR, 4))[0], struct.unpack("<I", rd(al.FOLDER_CNT, 4))[0]
    out.append(f"al_fillnow: state {st}, folder {ptr:#x}, {cnt}")
    if st != 1:
        out.append("not written (the store, the screen or the folder): nothing else written; `on` again later")
        return out
    if ptr == TITEMS:
        for k in range(cnt):
            it = rd(TITEMS + al.ISIZE * k, al.ISIZE)
            long = rd(TNAMES + (al.ROOM + 1) * k, al.ROOM + 1).split(bytes(1))[0].decode("latin-1") \
                if it[0x2A:0x2C] == bytes(al.TAG) else ""
            out.append(f"  {k:3d}: number {it[0x29]:3d} pid {struct.unpack_from('<H', it, 12)[0]} "
                       f"{it[14:40].split(bytes(1))[0].decode('latin-1')!r} {long!r}")
    poke.patch_atomic(al.ASSIGN_WORD, plan.stub_new)
    check(al.ASSIGN_WORD, plan.stub_new, "assign stub word")
    for what, a, _, new in plan.sites:
        poke.patch_atomic(a, new)
        check(a, new, what)
    return out


def off(plan, rd, poke):
    """Every hook back as the image has it, for this trial or an earlier version's; nothing when none is on."""
    st, lines = state(plan, rd)
    if st not in ("this", "earlier"):
        return lines + [f"no trial on the unit ({st}: a restart has undone it, or another image runs): nothing written"]
    out = lines
    for what, a, b in (("count", al.FOLDER_CNT, struct.pack("<I", plan.info["ntypes"])),
                       ("pointer", al.FOLDER_PTR, struct.pack("<I", plan.info["folder"])),
                       ("assign stub word", al.ASSIGN_WORD, plan.stub_old)) + \
            tuple((what, a, old) for what, a, old, _ in plan.sites):
        if rd(a, len(b)) != b:
            poke.patch_atomic(a, b)
            assert rd(a, len(b)) == b, what
            out.append(f"back: {what} at {a:#x}")
    return out


def main():
    a = sys.argv[1:]
    go = "--go" in a
    a = [x for x in a if x != "--go"]
    if len(a) == 1:
        a = ["plan"] + a
    if len(a) != 2 or a[0] not in ("plan", "state", "on", "off"):
        sys.exit(__doc__)
    cmd, hxf = a
    plan = Plan(hxf)
    plan.print()
    if cmd == "plan" or not go:
        print(f"\ndry run: nothing connected, nothing written (`{cmd}` needs --go)")
        return
    os.environ.setdefault("HX_LIVE_JSON", hxf + ".live.json")      # floor_poke reads it when it is imported
    import floor_poke
    import floor_peek
    live = json.load(open(os.environ.get("HX_LIVE_JSON") or hxf + ".live.json"))
    assert live.get("hxf_md5") == plan.hxf_md5, "the live.json is not this image's"
    with floor_poke.Poke() as poke:
        pk = floor_peek.Peek(poke.ctl)
        try:
            ok, lines = reads(plan, pk.read)
            print("\n".join(lines))
            if cmd == "state":
                return
            if cmd == "on":
                if not ok:
                    sys.exit("the unit is not as the image: nothing written")
                poke.enable_bulk()
                print("\n".join(on(plan, pk.read, poke)))
            else:
                print("\n".join(off(plan, pk.read, poke)))
        finally:
            pk.close()


if __name__ == "__main__":
    main()
