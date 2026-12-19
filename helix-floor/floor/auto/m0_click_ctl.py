"""Developer tool, from the PC: load the audio core's click engine (m0_click.py) into a running Floor, arm it, drive its
control block, and give it sounds. (The METRONOME=1 image carries the engine and the bank itself: stage_metro.py.)

  m0_click_ctl.py load [--keep-ctl]            disarm, then write the code and the data (--keep-ctl: not the control
                                               block's words +0..+16, which the M4 side may own; from +20 on)
  m0_click_ctl.py arm | disarm                 the interrupt's tx pointer 0x20009518: the engine / the stock's
  m0_click_ctl.py set [--bpm N] [--accent N] [--level N] [--on | --off] [--restart]
  m0_click_ctl.py wav NORMAL.wav ACCENT.wav [--max-ms N] [--to free|sdram]
  m0_click_ctl.py wav --synth woodblock|rimshot|cowbell|hihat|beep [--max-ms N] [--to free|sdram]
  m0_click_ctl.py wav --count DIR [--max-ms N]  one.wav .. twelve.wav from DIR (spoken by Windows first if missing)
  m0_click_ctl.py bank [--cur N] [--dry DIR]   build the sound bank (CLICK, WOODBLOCK, CLAVES, COWBELL, AGOGO, STICK,
                                               COUNT, OFF) in SDRAM, upload it, apply entry N (default 0) to the engine
  m0_click_ctl.py bank --export DIR            write the prepared sounds as WAVs (sounds/metronome: the build's inputs)
  m0_click_ctl.py bank --use N                 apply entry N of the bank on the unit; its cur := N
  (any command) --code-at A --data-at A        the places (default: code 0x20006754 in the gap, data 0x20009970)
  wav ... --dry DIR                            no unit: write the prepared sounds there and print their sizes

`set` writes each word with patch_atomic (one word store: the engine never sees half a period); --restart writes a new
restart counter (the next frame starts a beat, the bar's first). The host computes period = 2,880,000 / BPM (frames at
48 kHz). `load` first points the interrupt back at the stock callback (the code it writes may be running: a tone or
an earlier click); a full load leaves the engine off: play with `set --on --restart`.

`wav` prepares the sounds (any WAV: mono mix, 48 kHz, leading silence trimmed, cut to fit, a short fade-out, the peak at
-6 dBFS as the built-in click), turns the click off, writes the samples and the slots, then sets `on` as --restore
says (default off). A click and its accent go to the free area after the slots (--to free, about 48 ms each) or
to SDRAM (--to sdram); a count goes to SDRAM too (beat n of the bar says n; `normal`, the sound without a bar,
stays). In SDRAM they go after the last sample of the
bank on the unit (its table read first), or after where its table goes when there is none, so they never overwrite a
loaded bank (a later `bank` upload may overwrite them, and then sets the engine's slots itself). SDRAM writes need
the fast transfer (live.json beside this tool, or HX_LIVE_JSON).

The bank (BANK = 0x29830000, shared with the M4 side): +0 'SNDB' 0x42444E53, +4 n (1..16), +8 cur (the entry in
use), +12 0; entries from +16, 128 B each: name[12] (upper case, NUL padded, <= 10 chars), 0, normal {addr, len},
beat[12] {addr, len}; the samples from BANK + 0x1000. Applying an entry writes each of the engine's 13 slots as
len := 0, addr, len. The last entry, OFF, has every slot empty: no sound (the metronome only shows).
The WAVs: the folder --vcsl names, and --count (by default the folder count beside it).

Needs a build with the screen mirror and its poke (every --mix build), HX Edit closed unless the link goes through
HX Edit Unbound's bridge. A restart undoes it all. Test: test_m0_click_ctl.py."""
import argparse
import hashlib
import os
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import m0_click as C  # noqa: E402
import metro_bank as MB  # noqa: E402

BPM = (20, 400)
SDRAM = (0x29830000, 0x29900000)    # free SDRAM for sounds (docs/firmware_map.json: metro-sounds-sdram)
BANK, BANK_END = MB.BANK, MB.END    # the sound bank: its table, then its samples (from BANK + BANK_SAMPLES)
BANK_MAGIC, BANK_SAMPLES, ENTRY, MAX_ENTRIES = MB.MAGIC, MB.SAMPLES, MB.ENTRY, MB.MAX_ENTRIES      # 'SNDB'
COUNT_MS = 800
# the bank's entries: name, (normal, accent) WAVs in --vcsl (or "click": the built-in bursts, "count": the
# spoken count), the longest ms, the normal beat's gain below the accent (dB)
BANK_ENTRIES = (("CLICK", "click", None, 0), ("WOODBLOCK", ("woodblock_n", "woodblock_a"), 250, -6),
                ("CLAVES", ("claves_n", "claves_a"), 250, -6), ("COWBELL", ("cowbell_n", "cowbell_a"), 300, -6),
                ("AGOGO", ("agogo_n", "agogo_a"), 300, -3), ("STICK", ("stick_n", "stick_n"), 250, -8),
                ("COUNT", "count", COUNT_MS, 0), ("OFF", "off", None, 0))   # OFF: every slot empty (silent)


def period(bpm):
    if not BPM[0] <= bpm <= BPM[1]:
        raise ValueError(f"BPM {bpm}: {BPM[0]}..{BPM[1]}")
    return C.period(bpm)


def words(ctl, bpm=None, accent=None, level=None, on=None, restart=None):
    """-> [(address, word)] in the order to write: the settings, restart, then on (a restart written while off is seen
    by the first frame on: no stale count)."""
    out = []
    if bpm is not None:
        out.append((ctl + C.OFF["period"], period(bpm)))
    if accent is not None:
        assert 0 <= accent <= 12, f"accent {accent}: 0..12 (0/1: no downbeat)"
        out.append((ctl + C.OFF["accent"], accent))
    if level is not None:
        assert 0 <= level <= 7, f"level {level}: a right shift 0..7 (0 = -6 dBFS, each step -6 dB)"
        out.append((ctl + C.OFF["level"], level))
    if restart is not None:
        out.append((ctl + C.OFF["restart"], restart & 0xFFFFFFFF))
    if on is not None:
        out.append((ctl + C.OFF["on"], int(on)))
    return out


# ---- sounds: a plan of writes (no unit), then the upload

def room(where, code_at, data_at, head=None):
    """(start, end) for samples: the free area after the slots, or SDRAM after the bank whose table is `head` (the
    bank's first bytes as on the unit; none there: after where its table goes)."""
    return C.budget(code_at, data_at) if where == "free" else (after_bank(head), SDRAM[1])


def after_bank(head):
    """The first SDRAM address past a bank's samples (word aligned), from its table; BANK + BANK_SAMPLES when head
    holds no bank."""
    end = BANK + BANK_SAMPLES
    if head and len(head) >= 16 and struct.unpack_from("<I", head)[0] == BANK_MAGIC:
        n = min(struct.unpack_from("<I", head, 4)[0], MAX_ENTRIES, (len(head) - 16) // ENTRY)
        for i in range(n):
            words = struct.unpack_from("<26I", head, 16 + i * ENTRY + 16)
            for addr, count in zip(words[0::2], words[1::2]):
                if BANK <= addr < SDRAM[1]:
                    end = max(end, addr + 2 * count)
    return min(end + 3 & ~3, SDRAM[1])


def read_bank_head(p):
    """The bank's table as on the unit (the peek reads SDRAM)."""
    import floor_peek
    pk = floor_peek.Peek(p.ctl)
    try:
        return pk.read(BANK, 16 + MAX_ENTRIES * ENTRY)
    finally:
        pk.screen()


def plan_pair(normal, accent, ctl, start, end):
    """A click and its accent (int16 lists) at start -> (samples [(addr, bytes)], slots [(addr, words)]): slot normal
    and beats 1..11 the click, beat 0 the accent."""
    assert start + 2 * (len(normal) + len(accent)) <= end, "the sounds are longer than the room"
    n_at, a_at = start, start + 2 * len(normal)
    blob = struct.pack(f"<{len(normal) + len(accent)}h", *normal, *accent)
    slots = C.table((n_at, len(normal)), (a_at, len(accent)))
    return [(start, blob)], [(ctl + C.OFF["normal"], sum(slots, ()))]


def plan_count(sounds, ctl, start, end):
    """Up to 12 sounds (beat 1's first) at start -> beat slots 0..n-1 (normal and later beats unchanged)."""
    assert 0 < len(sounds) <= C.NBEATS
    blob, slots, at = b"", (), start
    for x in sounds:
        blob += struct.pack(f"<{len(x)}h", *x)
        slots += (at, len(x))
        at += 2 * len(x)
    assert at <= end, "the count is longer than the room"
    return [(start, blob)], [(ctl + C.OFF["beat0"], slots)]


def upload(p, samples, slots, ctl, on, put=None):
    """The click off, the samples, the slots (16 bytes a patch_atomic: each slot's address and count together), then
    `on` (given). -> on."""
    put = put or p.write
    p.patch_atomic(ctl + C.OFF["on"], struct.pack("<I", 0))
    for addr, blob in samples:
        put(addr, blob)
    for addr, ws in slots:
        for i in range(0, len(ws), 4):
            p.patch_atomic(addr + 4 * i, struct.pack(f"<{len(ws[i:i + 4])}I", *ws[i:i + 4]))
    p.patch_atomic(ctl + C.OFF["on"], struct.pack("<I", on))
    return on


def sounds_for(a, start, end):
    """-> ("pair", normal, accent) or ("count", [12 sounds]): int16 lists, from the wav arguments."""
    import numpy as np
    import click_sounds as S
    n_max = None if a.max_ms is None else a.max_ms * C.FS // 1000
    if a.count:
        missing = [w for w in S.COUNT if not os.path.isfile(os.path.join(a.count, f"{w}.wav"))]
        if missing:
            S.tts(missing, a.count)
        cap = (a.max_ms or COUNT_MS) * C.FS // 1000
        xs = [S.prepare(*S.read_wav(os.path.join(a.count, f"{w}.wav")), lead_db=-35, tail_db=-30) for w in S.COUNT]
        return ("count", [S.finish(x, cap) for x in xs])
    if a.synth:
        xs = [S.trim(np.asarray(x)) for x in S.synth(a.synth)]
    else:
        if len(a.files) != 2:
            raise SystemExit("wav: NORMAL.wav ACCENT.wav, or --synth NAME, or --count DIR")
        xs = [S.prepare(*S.read_wav(f)) for f in a.files]
    xs = [x if n_max is None else x[:n_max] for x in xs]
    na, nb = S.fit(len(xs[0]), len(xs[1]), (end - start) // 2)
    g = 10 ** (a.normal_db / 20)                # --normal-db: the normal click this much below the accent
    normal = [int(round(v * g)) for v in S.finish(xs[0], na)]
    return ("pair", normal, S.finish(xs[1], nb))


def wav(a, syms):
    import click_sounds as S
    where = "sdram" if a.count else a.to
    p = None
    if where == "sdram" and not a.dry:                  # after the bank on the unit, never over it
        import floor_poke
        p = floor_poke.Poke()
    try:
        start, end = room(where, a.code_at, a.data_at, read_bank_head(p) if p else None)
        _wav(a, syms, S, where, start, end, p)
    finally:
        if p:
            p.close()


def _wav(a, syms, S, where, start, end, p):
    got = sounds_for(a, start, end)
    if got[0] == "count":
        samples, slots = plan_count(got[1], syms["ctl"], start, end)
        named = list(zip(S.COUNT, got[1]))
    else:
        samples, slots = plan_pair(got[1], got[2], syms["ctl"], start, end)
        named = [("normal", got[1]), ("accent", got[2])]
    for name, x in named:
        print(f"  {name}: {len(x)} samples ({1000 * len(x) / C.FS:.1f} ms)")
    blob = samples[0][1]
    print(f"samples {len(blob)} B at {start:#x} ({where}, room {end - start} B), md5 {hashlib.md5(blob).hexdigest()}")
    if a.dry:
        os.makedirs(a.dry, exist_ok=True)
        for name, x in named:
            S.write_wav(os.path.join(a.dry, f"{name}.wav"), x)
        return
    import floor_poke
    own = p is None
    p = p or floor_poke.Poke()
    try:
        put = fast_put(p) if where == "sdram" or len(blob) > 256 else None
        on = upload(p, samples, slots, syms["ctl"], on={"on": 1, "off": 0}[a.restore], put=put)
        print(f"uploaded; on = {on}")
    finally:
        if own:
            p.close()


# ---- the sound bank (SDRAM): {magic, n, cur, 0}, n entries of 128 B {name[12], 0, normal, beat[12]}, the samples

def bank_sounds(vcsl, count_dir):
    """-> [(name, normal, [beat0..11])] int16 lists, in BANK_ENTRIES' order (beat0 = the accent for a pair; the
    count's normal: the built-in click, for a bar of 0/1)."""
    import click_sounds as S
    out = []
    for name, src, ms, normal_db in BANK_ENTRIES:
        if src == "click":
            n, acc = C.burst(C.FREQ), C.burst(C.FREQ_DOWN)
            out.append((name, n, [acc] + [n] * (C.NBEATS - 1)))
        elif src == "count":
            cap = ms * C.FS // 1000
            words = [S.finish(S.prepare(*S.read_wav(os.path.join(count_dir, f"{w}.wav")), lead_db=-35, tail_db=-30),
                              cap) for w in S.COUNT]
            out.append((name, C.burst(C.FREQ), words))
        elif src == "off":
            none = []
            out.append((name, none, [none] * C.NBEATS))
        else:
            cap = ms * C.FS // 1000
            xn, xa = (S.prepare(*S.read_wav(os.path.join(vcsl, f"{f}.wav")))[:cap] for f in src)
            g = 10 ** (normal_db / 20)
            n = [int(round(v * g)) for v in S.finish(xn, len(xn))]
            out.append((name, n, [S.finish(xa, len(xa))] + [n] * (C.NBEATS - 1)))
    return out


def build_bank(entries, base=BANK, end=BANK_END, cur=0):
    """[(name, normal, beats)] -> (the bank's bytes from base, [each entry's 26 slot words]); see metro_bank.pack."""
    return MB.pack(entries, base, end, cur)


def export_sounds(entries, folder):
    """The prepared sounds of bank_sounds' entries -> WAVs in folder (metro_bank.sounds reads them back): <name>_normal,
    <name>_beat1 (the bar's first beat), count_<word>; not CLICK (the engine's bursts) nor OFF."""
    import click_sounds as S
    os.makedirs(folder, exist_ok=True)
    files = []
    for name, normal, beats in entries:
        low = name.lower()
        if name == "COUNT":
            files += [(f"count_{w}", x) for w, x in zip(S.COUNT, beats)]
        elif name not in ("CLICK", "OFF"):
            files += [(f"{low}_normal", normal), (f"{low}_beat1", beats[0])]
    for f, x in files:
        S.write_wav(os.path.join(folder, f + ".wav"), x)
    return [f for f, _ in files]


def apply_entry(p, ctl, words):
    """Entry's 26 words -> the engine's slots (normal, beat0..11): each pair len := 0, addr, len (one word store each:
    a pair torn by the audio core's read is at worst one silent beat)."""
    for k in range(len(words) // 2):
        at = ctl + C.OFF["normal"] + 8 * k
        for addr, w in ((at + 4, 0), (at, words[2 * k]), (at + 4, words[2 * k + 1])):
            p.patch_atomic(addr, struct.pack("<I", w))


def bank(a, syms):
    if not a.vcsl:
        raise SystemExit("bank: name the folder of its WAVs with --vcsl")
    entries = bank_sounds(a.vcsl, a.count or os.path.join(a.vcsl, "..", "count"))
    if getattr(a, "export", None):
        files = export_sounds(entries, a.export)
        print(f"{len(files)} WAVs (16-bit mono 48 kHz) in {a.export}: {', '.join(files)}")
        return entries, None
    cur = a.cur
    blob, tables = build_bank(entries, cur=cur)
    for (name, normal, beats), t in zip(entries, tables):
        ms = 1000 * len(beats[0]) / C.FS
        print(f"  {name:10} normal {len(normal):5} beat0 {len(beats[0]):5} samples ({ms:.0f} ms)")
    print(f"bank {len(blob)} B at {BANK:#x}..{BANK + len(blob):#x} (room {BANK_END - BANK}), "
          f"md5 {hashlib.md5(blob).hexdigest()}; {len(entries)} entries, cur {cur}")
    if a.dry:
        os.makedirs(a.dry, exist_ok=True)
        open(os.path.join(a.dry, "bank.bin"), "wb").write(blob)
        return blob, tables
    import floor_poke
    with floor_poke.Poke() as p:
        on = {"on": 1, "off": 0}[a.restore]
        p.patch_atomic(syms["ctl"] + C.OFF["on"], struct.pack("<I", 0))
        fast_put(p)(BANK, blob)
        apply_entry(p, syms["ctl"], tables[cur])
        p.patch_atomic(syms["ctl"] + C.OFF["on"], struct.pack("<I", on))
        print(f"uploaded, entry {cur} ({entries[cur][0]}) applied; on = {on}")
    return blob, tables


def bank_use(p, ctl, n):
    """Entry n of the bank on the unit (its table read back by the peek) -> the engine; cur := n."""
    head = read_bank_head(p)
    magic, count = struct.unpack_from("<2I", head)
    if magic != BANK_MAGIC or not 0 <= n < count:
        raise SystemExit(f"bank at {BANK:#x}: magic {magic:#x}, {count} entries: no entry {n} (run `bank` first)")
    words = struct.unpack_from("<26I", head, 16 + n * ENTRY + 16)
    apply_entry(p, ctl, words)
    p.write(BANK + 8, struct.pack("<I", n))
    return head[16 + n * ENTRY:16 + n * ENTRY + 12].rstrip(b"\0").decode()


def fast_put(p):
    """write_bulk when the fast transfer is there; else byte by byte (refused past 4 KB: far too slow)."""
    import floor_poke
    if os.path.isfile(floor_poke.LIVE):
        p.enable_bulk()
        return lambda addr, data: p.write_bulk(addr, data) if len(data) >= 32 else p.write(addr, data)

    def slow(addr, data):
        if len(data) > 4096:
            raise SystemExit(f"{len(data)} B: needs the fast transfer (live.json: {floor_poke.LIVE})")
        p.write(addr, data)
    return slow


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("load", "arm", "disarm", "set", "wav", "bank"))
    ap.add_argument("files", nargs="*")
    ap.add_argument("--code-at", type=lambda s: int(s, 0), default=C.GAP[0])
    ap.add_argument("--data-at", type=lambda s: int(s, 0), default=C.FREE[0])
    ap.add_argument("--keep-ctl", action="store_true")
    ap.add_argument("--bpm", type=float)
    ap.add_argument("--accent", type=int)
    ap.add_argument("--level", type=int)
    ap.add_argument("--on", dest="on", action="store_true", default=None)
    ap.add_argument("--off", dest="on", action="store_false")
    ap.add_argument("--restart", action="store_true")
    ap.add_argument("--synth")
    ap.add_argument("--count")
    ap.add_argument("--max-ms", type=int)
    ap.add_argument("--to", choices=("free", "sdram"), default="free")
    ap.add_argument("--restore", choices=("on", "off"), default="off")
    ap.add_argument("--dry")
    ap.add_argument("--use", type=int)
    ap.add_argument("--export")
    ap.add_argument("--cur", type=int, default=0)
    ap.add_argument("--vcsl", help="the folder of the bank's WAVs (bank)")
    ap.add_argument("--normal-db", type=float, default=0.0)
    a = ap.parse_args(argv)
    code, data, syms = C.build(a.code_at, a.data_at)
    if a.cmd == "wav":
        return wav(a, syms)
    if a.cmd == "bank":
        if a.use is not None:
            import floor_poke
            with floor_poke.Poke() as p:
                print(f"entry {a.use} ({bank_use(p, syms['ctl'], a.use)}) applied; cur = {a.use}")
            return
        return bank(a, syms)
    todo = words(syms["ctl"], a.bpm, a.accent, a.level, a.on, int(time.time() * 1000) if a.restart else None) \
        if a.cmd == "set" else []
    if a.cmd == "set" and not todo:
        ap.error("set: nothing to set")
    import floor_poke
    with floor_poke.Poke() as p:
        if a.cmd == "load":
            p.patch_atomic(C.TX_POINTER, struct.pack("<I", C.STOCK_TX))
            skip = C.OFF["count"] if a.keep_ctl else 0
            fast_put(p)(a.data_at + skip, data[skip:])
            p.write(a.code_at, code)
            print(f"disarmed, loaded: code {len(code)} B at {a.code_at:#x} (click_tx), data {len(data) - skip} B at "
                  f"{a.data_at + skip:#x}" + (" (the control block kept)" if skip else " (ctl, off)"))
        elif a.cmd in ("arm", "disarm"):
            ptr = syms["click_tx"] | 1 if a.cmd == "arm" else C.STOCK_TX
            p.patch_atomic(C.TX_POINTER, struct.pack("<I", ptr))
            print(f"{a.cmd}ed: {C.TX_POINTER:#x} = {ptr:#x}")
        else:
            for addr, w in todo:
                p.patch_atomic(addr, struct.pack("<I", w))
            print("set: " + ", ".join(f"{addr:#x} = {w}" for addr, w in todo))


if __name__ == "__main__":
    main()
