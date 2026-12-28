"""HGT1 (NAM_KEY_TITLE=1, key_title_arm.py, docs/HGT_TEST1.md): the title and stereo-icon hooks in test_save_guard's
Thumb interpreter, from the patched stock sites through the caves, with stubs of the two stock title calls.

T (from 0x280ac1b2): Hard Gate Key (382) and Hard Gate Key Stereo (518) set the title "Hard Gate Key" (64 bytes
readable, NUL padded); any other block sets the name the stock code read (sb); then on at 0x280ac1b8 (the title
row's hook, title_row.SITE) with r4..r11 and sp as they came.
C (from 0x280ac1f0): 518 -> the stock stereo icon 0x280ac54e; 382 and every other block take the stock 4
instructions: folder "Ster..." -> 0x280ac52e, else 0x280ac1fa, with r2 = 'Ster', r3 = the folder's first word and r0
as they came."""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import key_title_arm as kt  # noqa: E402
import test_save_guard as t  # noqa: E402

# pinned here, not taken from the module
TITLE, RESUME, SET_TEXT = 0x280AC1B2, 0x280AC1B8, 0x280CD30C
ICON, STER_PATH, NOT_STER, STEREO_ICON = 0x280AC1F0, 0x280AC52E, 0x280AC1FA, 0x280AC54E
HGK, HGKS = 382, 518
CAVE = 0x28070000                                  # stage_main.KEY_HOME (in reach of the title's bl)
DESC, NAMEBUF = 0x20300000, 0x20020000


def setup(pid, title_pids=(HGK, HGKS), icon_pids=(HGKS,), real=None):
    code, ot, oc = kt.build(list(title_pids), list(icon_pids))
    c = t.Cpu()
    c.load(CAVE, code)
    for s, b in [(TITLE, bytes.fromhex("4846")), *kt.site_patches(CAVE + ot, None if oc is None else CAVE + oc).items()]:
        c.load(s, b)
    regs = {k: 0x4000 + 0x19 * k for k in range(4, 12)}
    regs[6], regs[9] = DESC, NAMEBUF
    for k, v in regs.items():
        c.r[k] = v
    c.r[13], c.r[14] = t.SP0, 0xDEAD
    for k, b in enumerate(struct.pack("<I", pid)):
        c.w8(DESC + 1 + k, b)
    c.w8(DESC + 12, 3); c.w8(DESC + 13, 3)
    c.load(NAMEBUF, b"Hard Gate\0")
    if real is not None:
        c.load(0x2802000C, struct.pack("<I", real))         # model_names.py: the set of names in place
    return c, regs, oc


def run_title(pid, **kw):
    c, regs, _ = setup(pid, **kw)
    calls = []

    def stub(name):
        def f(cpu):
            assert cpu.r[13] == t.SP0
            calls.append(("set", bytes(cpu.r8(cpu.r[0] + k) for k in range(0x40))))
            for k in (0, 1, 2, 3, 12):
                cpu.r[k] = 0x6E6E0000 + k
            cpu.go(cpu.r[14])
        return f
    c.stubs[SET_TEXT] = stub("set")
    c.run(TITLE, RESUME, limit=400)
    assert c.r[13] == t.SP0 and [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)]
    assert [x[0] for x in calls] == ["set"], calls
    return calls[0][1].split(b"\0")[0], calls[0][1]


def run_icon(pid, folder, **kw):
    c, regs, oc = setup(pid, **kw)
    c.load(t.SP0 + 0x64, folder.ljust(17, b"\0")[:17])
    c.r[0], c.r[1] = 0x0A0A0A0A, 0x0B0B0B0B
    ends = {STER_PATH, NOT_STER, STEREO_ICON}
    for e in ends:
        c.stubs[e] = (lambda e: lambda cpu: (_ for _ in ()).throw(t.Stop(e)))(e)
    try:
        c.run(ICON, None, limit=200)
    except t.Stop as s:
        where = s.args[0]
    assert c.r[13] == t.SP0 and [c.r[k] for k in range(4, 12)] == [regs[k] for k in range(4, 12)] and c.r[0] == 0x0A0A0A0A
    if where != STEREO_ICON:                       # the stock paths: r2 = 'Ster', r3 = the folder's first word
        assert c.r[2] == struct.unpack("<I", b"Ster")[0] and c.r[3] == struct.unpack("<I", folder.ljust(4, b"\0")[:4])[0]
    return where


def main():
    k = b"Hard Gate Key"
    cases = [
        ("T: Hard Gate Key -> 'Hard Gate Key'", run_title(HGK)[0], k),
        ("T: Hard Gate Key Stereo -> 'Hard Gate Key'", run_title(HGKS)[0], k),
        ("T: the text is 64 bytes, NUL padded", run_title(HGKS)[1], k.ljust(64, b"\0")),
        ("T: stock Hard Gate (122) -> the stock name", run_title(122)[0], b"Hard Gate"),
        ("T: NAM A2 Lite (380) -> the stock name", run_title(380)[0], b"Hard Gate"),
        ("T: 381 -> the stock name", run_title(381)[0], b"Hard Gate"),
        ("T: 384 -> the stock name", run_title(384)[0], b"Hard Gate"),
        ("T: 382 + 0x10000 -> the stock name", run_title(HGK + 0x10000)[0], b"Hard Gate"),
        ("T: mono only (no stereo model): 382 -> 'Hard Gate Key'", run_title(HGK, title_pids=(HGK,), icon_pids=())[0], k),
        ("C: Hard Gate Key Stereo (folder Sidechain) -> stereo icon", run_icon(HGKS, b"Sidechain"), STEREO_ICON),
        ("C: Hard Gate Key (folder Sidechain) -> stock, not Ster", run_icon(HGK, b"Sidechain"), NOT_STER),
        ("C: stock Hard Gate Stereo (folder Stereo) -> stock Ster path", run_icon(127, b"Stereo"), STER_PATH),
        ("C: stock Hard Gate (folder Mono) -> stock, not Ster", run_icon(122, b"Mono"), NOT_STER),
        ("C: a Legacy block -> stock, not Ster", run_icon(55, b"Legacy"), NOT_STER),
        ("C: 518 + 0x10000 (folder Stereo) -> stock Ster path", run_icon(HGKS + 0x10000, b"Stereo"), STER_PATH),
    ]
    nk, both = b"Noise Gate Key", ((HGK, "Hard Gate Key"), (HGKS, "Hard Gate Key"), (381, "Noise Gate Key"), (605, "Noise Gate Key"))
    kw = {"title_pids": both, "icon_pids": (HGKS, 605)}               # NAM_KEY_NOISE: a title per model
    for pid, want in ((HGK, k), (HGKS, k), (381, nk), (605, nk), (123, b"Hard Gate"), (128, b"Hard Gate"), (604, b"Hard Gate")):
        cases.append((f"T, two titles: {pid} -> {want.decode()!r}", run_title(pid, **kw)[0], want))
    cases.append(("T, two titles: 64 bytes, NUL padded", run_title(605, **kw)[1], nk.ljust(64, b"\0")))
    for pid, folder, want in ((605, b"Sidechain", STEREO_ICON), (HGKS, b"Sidechain", STEREO_ICON), (381, b"Sidechain", NOT_STER),
                              (128, b"Stereo", STER_PATH)):
        cases.append((f"C, two stereo models: {pid} ({folder.decode()})", run_icon(pid, folder, **kw), want))
    # more than 26 blocks: the ids are searched in a table (kt.MAX_COMPARES)
    ids = [p for p in range(381, 416) if p not in (384, 390)][:32]
    big = [(p, f"Block {k // 2} Key") for k, p in enumerate(ids)]
    kw = {"title_pids": big, "icon_pids": ids[1::2]}
    assert len(big) > kt.MAX_COMPARES >= 26 and len(kt.groups(big)) == 16
    for p in range(378, 420):
        want = dict(big).get(p, "Hard Gate").encode()
        cases.append((f"T, 32 blocks: {p} -> {want.decode()!r}", run_title(p, **kw)[0], want))
        cases.append((f"C, 32 blocks: {p}", run_icon(p, b"Sidechain", **kw), STEREO_ICON if p in ids[1::2] else NOT_STER))
    cases.append(("T, 32 blocks: 64 bytes, NUL padded", run_title(ids[-1], **kw)[1], b"Block 15 Key".ljust(64, b"\0")))
    cases.append(("T, 32 blocks: 382 + 0x10000 -> the stock name", run_title(HGK + 0x10000, **kw)[0], b"Hard Gate"))
    # both sets of names (model_names.py): the title of the set in place, for few blocks and for many
    import model_names
    cases.append(("the word that says which set", model_names.HOME + model_names.HEAD_STATE, kt.NAMES_SET))
    three = [(HGK, "Hard Gate Key", "Hard Gate Key"), (449, "Mutant Filter Key", "Mu-Tron III Key"), (450, "Mutant Filter Key", "Mu-Tron III Key")]
    many = [(p, f"Block {k // 2} Key", f"Gear {k // 2} Key") for k, p in enumerate(ids)] + three[1:]
    for what, trio in (("3", three), ("34", many)):
        kw = {"title_pids": trio, "icon_pids": (450,)}
        for real in (0, 1):
            for p in [x[0] for x in trio] + [122, 448, 451, 0x10000 + 449]:
                want = {x[0]: x[1 + real] for x in trio}.get(p, "Hard Gate").encode()
                cases.append((f"T, both sets, {what} blocks: {p}, set {real} -> {want.decode()!r}", run_title(p, real=real, **kw)[1], want.ljust(64, b"\0") if p in [x[0] for x in trio] else run_title(p, real=real, **kw)[1]))
                cases.append((f"T, both sets, {what} blocks: {p}, set {real}: the text", run_title(p, real=real, **kw)[0], want))
        cases.append((f"C, both sets, {what} blocks", [run_icon(p, b"Sidechain", **kw) for p in (450, 449)], [STEREO_ICON, NOT_STER]))
    code, ot, oc = kt.build([HGK], [])
    cases.append(("no stereo model: no icon hook", (oc, sorted(kt.site_patches(CAVE + ot, oc))), (None, [TITLE + 2])))
    stock = {TITLE: "4846" "21f0aaf8", ICON: "584a" "199b" "9342" "00f09a81"}
    cases.append(("sites: stock bytes pinned", {va: b.hex() for va, b in kt.STOCK.items() if va != kt.ICON_LIT},
                  stock))
    cases.append(("sites: patches the stock length", {va: len(b) for va, b in kt.site_patches(0x28070000, 0x28070040).items()},
                  {TITLE + 2: 4, ICON: 10}))
    bad = [cc for cc in cases if cc[1] != cc[2]]
    for name, got, want in cases:
        print(f"{'ok ' if got == want else 'BAD'} {name}" + ("" if got == want else f": {got!r} != {want!r}"))
    print(f"Key title: {len(cases)} cases PASS" if not bad else f"FAIL {[b[0] for b in bad]}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
