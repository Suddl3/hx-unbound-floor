#!/usr/bin/env python3
"""Read the nam_floor5m meter from the Floor's USB audio: records a few seconds of the
"Digital Audio Interface (Line 6 Helix)" input with ffmpeg (or reads a recorded .wav / raw f32),
and prints each channel's cycles per NAM call (|sample| x 2^18): median, 99th percentile, max,
as % of the 150,000-cycle block.

usage: meter_read.py [seconds | file.wav | take.npy] [--device NAME] [--save take.npy] [--kind fn|nam]
           a meter image (build_floor2.py --meter, alone, with --mix or with --full): v4 frames. The reader finds them
           in the take, tells the two meters apart by field 7 (fn_meter, NAM Full builds: image L or F0L, cycles per
           call, the DSP's load from the stock idle word, which instance / F0L record / slot; nam_floor5m, every other
           build: cycles per call, the instance's blocks, the kernel's guards; --kind when field 7 fits neither) and
           prints that meter's report. A take with no v4 frame reads as the first meter's single-value signal (v1).
       meter_read.py --v2 [seconds | file.wav]       nam_floor5m's v2 frames
(The Floor's Windows capture endpoint is 1 channel: USB 1, main L, comes in duplicated.)
"""
import subprocess
import os
import sys

import numpy as np

DEVICE = os.environ.get("METER_DEVICE", "Digital Audio Interface (Line 6 Helix)")   # "ASIO": the ASIO Helix driver; "WDMKS": its WDM-KS input
RATE, BLOCK = 48000, 150000


def record(seconds, device):
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "dshow", "-sample_rate", str(RATE),
           "-i", f"audio={device}", "-t", str(seconds), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return raw


def load(path):
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path, "-f", "f32le", "-"]
    return subprocess.run(cmd, capture_output=True, check=True).stdout


def record_asio(seconds):
    """USB 1/2 from the ASIO Helix driver (no Windows mixer, sample exact); 2 x N float."""
    os.environ["SD_ENABLE_ASIO"] = "1"
    import sounddevice as sd
    dev = [i for i, d in enumerate(sd.query_devices()) if d["name"] == "ASIO Helix"][0]
    x = sd.rec(int(seconds * 48000), samplerate=48000, channels=8, device=dev, dtype="float32", blocking=True)
    return x[:, :2].T


def record_wdmks(seconds):
    """USB 1/2 from the Helix's WDM-KS input (kernel streaming: no Windows mixer, sample exact, 48 kHz asked of
    the driver). For PCs where the Windows capture endpoint is not listed (e.g. a remote session); 2 x N float."""
    import sounddevice as sd
    dev = [i for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] >= 2 and "Line 6 Helix" in d["name"]
           and sd.query_hostapis(d["hostapi"])["name"] == "Windows WDM-KS"][0]
    x = sd.rec(int(seconds * 48000), samplerate=48000, channels=8, device=dev, dtype="float32", blocking=True)
    return x[:, :2].T


def channels(path_or_seconds, device):
    if device == "ASIO":
        return record_asio(float(path_or_seconds))
    if device == "WDMKS" and str(path_or_seconds).replace(".", "").isdigit():
        return record_wdmks(float(path_or_seconds))
    if str(path_or_seconds).replace(".", "").isdigit():
        raw = record(float(path_or_seconds), device)
    else:
        raw = load(path_or_seconds)
    x = np.frombuffer(raw, dtype="<f4")
    nch = 2 if x.size % 2 == 0 else 1
    return x.reshape(-1, nch).T


def report(ch, name):
    c = np.abs(ch) * 2 ** 18
    c = c[c > 1000]                      # (silence or a sign change sample)
    if c.size < RATE // 10:
        print(f"{name}: no meter signal")
        return
    q = np.percentile(c, [50, 99, 100])
    print(f"{name}: cycles per call median {q[0]:,.0f} ({q[0] / BLOCK:.1%}), "
          f"99% {q[1]:,.0f} ({q[1] / BLOCK:.1%}), max {q[2]:,.0f} ({q[2] / BLOCK:.1%})")


def report_v2(ch):
    """nam_floor5m v2: 16-sample frames of four 4-sample fields (+cycles/8, -polls, +DM/16, -PM/16)."""
    n = np.round(ch * 32768).astype(np.int64)
    best = None
    for p in range(16):                  # the phase whose 4-sample groups are constant, signs + - + -
        m = (len(n) - p) // 16
        f = n[p:p + 16 * m].reshape(m, 4, 4)
        ok = (f == f[:, :, :1]).all(axis=2).mean()
        sg = (np.sign(f[:, :, 0]) == np.array([1, -1, 1, -1])).mean()
        score = ok + sg
        if best is None or score > best[0]:
            best = (score, f[:, :, 0])
    g = best[1]
    if np.var(g[:, 2]) > np.var(g[:, 0]):  # (cycles vary call to call; the addresses don't)
        g = g[:, [2, 3, 0, 1]]
    cyc, polls = g[:, 0] * 8, -g[:, 1]
    q = np.percentile(cyc, [50, 99, 100])
    print(f"frames {len(g)} (fit {best[0] / 2:.0%})")
    print(f"cycles per call: median {q[0]:,.0f} ({q[0] / BLOCK:.1%}), 99% {q[1]:,.0f}, max {q[2]:,.0f}")
    print(f"wait polls per call: median {np.median(polls):,.0f}, max {polls.max():,.0f}")
    dm = np.unique(g[:, 2] * 16 + 0x80000)
    pm = np.unique(-g[:, 3] * 16 + 0x80000)
    print("instance DM block (I0):", [hex(x) for x in dm[:4]], " PM block (I8):", [hex(x) for x in pm[:4]])


def v4_frames(ch):
    """The v4 frames of a take (nam_floor5m's and fn_meter's: 8 fields of 2 equal samples, signs + - + - + - + -,
    field 0 the calibration 16384 times the gain after the block): every 16-sample window whose pairs are equal and
    whose signs fit, the calibration the commonest field-0 value, windows at least 16 samples apart (a take that
    slips a sample, as unit recordings do, resynchronises at the next frame). -> (int array frames x 8 fields,
    divided by the gain; gain; share of the take's samples in frames) or None (silence, or no frame)."""
    v = np.round(np.asarray(ch, dtype=np.float64) * 32768).astype(np.int64)
    m = len(v) - 15
    if m < 16:
        return None
    a = np.stack([v[2 * k:2 * k + m] for k in range(8)])
    ok = (a == np.stack([v[2 * k + 1:2 * k + 1 + m] for k in range(8)])).all(axis=0) & (a[0] > 0)
    for k in range(1, 8):
        ok &= (a[k] <= 0) if k % 2 else (a[k] >= 0)
    st = np.flatnonzero(ok)
    if len(st) < 10:
        return None
    vals, cnt = np.unique(a[0, st], return_counts=True)
    # (the sign pattern also fits a window shifted by an even number of fields: starts at field 2, 4, 6 -> the same
    #  counts at other values. Field 0 is 16384 at the unit's gain 1; at another gain the largest of the common
    #  values: fields 2, 4 and 6 stay below 16384 x gain for every block seen: I0 < 0xC0000, idle x 100 <= 10000)
    common = vals[cnt >= cnt.max() / 2]
    cal = 16384 if 16384 in common else common.max()
    gain = cal / 16384
    if not 0.01 <= gain <= 4:
        return None
    st = st[np.abs(a[0, st] - cal) <= 1 + cal // 500]
    keep, last = [], -99
    for s in st.tolist():
        if s - last >= 16:
            keep.append(s)
            last = s
    if len(keep) < 10:
        return None
    g = a[:, keep].T.astype(float)
    return np.round(g / gain).astype(np.int64), gain, 16 * len(keep) / len(v)


def frame_kind(v):
    """Which meter wrote these frames (fields from v4_frames): "fn" (fn_meter, NAM Full builds: field 7 = -slot x 8, field
    4 the idle word x 100) or "nam" (nam_floor5m: field 7 = -(P_SLOT x 8 + 4 + 2 + S_INIT) while its bounds guards pass,
    field 4 the instance word, 0 / 1) -> the kind, or None when the field-7 pattern is neither (--kind says)."""
    low = (-v[:, 7]) & 7
    if (low == 0).mean() >= 0.9:
        return "fn"
    if ((low & 6) == 6).mean() >= 0.9:
        return "nam"
    return None


def report_nam(v, gain, fit):
    """nam_floor5m v4: 0 cal, 1 -cycles/8, 2 (I0-0x80000)/16, 3 -I8/64, 4 DM(3, I0), 5 / 6 DM(7, I0), 7 -state."""
    print(f"meter nam_floor5m (the builder mixes' Lite): frames {len(v)} (take {fit:.1%} frames); gain after the block "
          f"x{gain:.4f} ({20 * np.log10(max(gain, 1e-9)):+.2f} dB)")
    cyc = -v[:, 1] * 8
    q = np.percentile(cyc, [50, 99, 100])
    print(f"cycles per call (gain-corrected): median {q[0]:,.0f} ({q[0] / BLOCK:.1%}), 99% {q[1]:,.0f}, max {q[2]:,.0f}")
    print("I0 (DM block):", [hex(x * 16 + 0x80000) for x in np.unique(v[:, 2])[:4]],
          " I8 (PM block):", [hex(-x * 64) for x in np.unique(v[:, 3])[:4]])
    print("DM(3,I0) values seen:", np.unique(v[:, 4])[:6], " (1 = a knob write, cleared by the kernel)")
    print("DM(7,I0) top:", [hex(-x) for x in np.unique(v[:, 5])[:4]], " low:", np.unique(v[:, 6])[:4])
    for s in np.unique(-v[:, 7])[:4]:
        print(f"state {s}: P_SLOT {s >> 3}, DM guard {'ok' if s & 4 else 'FAIL'}, "
              f"PM guard {'ok' if s & 2 else 'FAIL'}, S_INIT {s & 1}")
    return dict(median=float(q[0]), p99=float(q[1]), max=float(q[2]), n=len(v), gain=float(gain))


# fn_meter (NAM Full's Lite-kind code): DSP 0's two big records by the caller's I0 (fn6b_f0l.I0_UNIT 0x9A316 / 0x9AA72;
# field 2 carries I0 >> 4). F0L13 / F0L14 run in them beside a Full; in a preset with no Full image L does (which code
# ran follows from the preset: a Full in it -> F0L)
RECORDS = {0x9A316 >> 4: "fx.13 (F0L13's record with a Full)", 0x9AA72 >> 4: "fx.14 (F0L14's record with a Full)"}
LITE_REF = (47_430, 3250)        # the builder mixes' NAM A2 Lite: cycles a call (median, 2026-11-29) at cost 3250


def report_fn(v, gain, fit):
    """fn_meter's frame: 0 cal, 1 -cycles/8, 2 (I0-0x80000)/16, 3 -I8/64, 4 idle % x 100, 5 / 6 DM(7, I0), 7 -slot x 8."""
    print(f"meter fn_meter (NAM Full builds): frames {len(v)} (take {fit:.1%} frames); gain after the block "
          f"x{gain:.4f} ({20 * np.log10(max(gain, 1e-9)):+.2f} dB)")
    if abs(gain - 1) > 1e-3:
        print(f"  (gain x{gain:.4f} != 1: each field reads within +-{1 / gain:.1f} of its value; cycles within +-{8 / gain:.0f})")
    out = {}
    groups, last = [], None                # field 2 (I0 >> 4) values within 2 of each other: one caller (gain rounding)
    for x in np.unique(v[:, 2]):
        if last is None or x - last > 2:
            groups.append([])
        groups[-1].append(x)
        last = x
    for g in groups:
        w = v[np.isin(v[:, 2], g)]
        if len(w) < max(10, len(v) // 100):
            continue
        i0 = int(np.median(w[:, 2]))
        a = i0 * 16 + 0x80000
        cyc = -w[:, 1] * 8
        q = np.percentile(cyc, [50, 99, 99.9, 100])
        load = 100 - w[:, 4] / 100
        slots = sorted(set(np.round(-w[:, 7] / 8).astype(int).tolist()))
        knob = [hex(((-int(t)) << 17) | int(lo)) for t, lo in sorted(set(zip(w[:, 5].tolist(), w[:, 6].tolist())))[:3]]
        name = next((t for r, t in RECORDS.items() if abs(r - (a >> 4)) <= 2), "another record")
        print(f"[I0 {a:#x}: {name}] I8 {-int(np.median(w[:, 3])) * 64:#x}, slot word {slots} (image L: 1 / 2; F0L: 1), "
              f"Model word {knob}, frames {len(w)}")
        print(f"  cycles a call: median {q[0]:,.0f} ({q[0] / BLOCK:.2%} of the block), 99% {q[1]:,.0f}, "
              f"99.9% {q[2]:,.0f}, max {q[3]:,.0f} ({q[3] / BLOCK:.2%})")
        print(f"  vs the mixes' A2 Lite ({LITE_REF[0]:,} at {LITE_REF[1]}): x{q[0] / LITE_REF[0]:.3f} -> cost "
              f"{LITE_REF[1] * q[0] / LITE_REF[0]:.0f} by ratio; the call alone {q[0] / BLOCK * 10000:.0f} units (median), "
              f"{q[3] / BLOCK * 10000:.0f} (max)")
        print(f"  DSP load (stock idle word): median {np.median(load):.2f}%, min {load.min():.2f}%, max {load.max():.2f}%")
        out[a] = dict(i0=a, record=name, n=len(w), median=float(q[0]), p99=float(q[1]), p999=float(q[2]),
                      max=float(q[3]), load=float(np.median(load)), slots=slots, gain=float(gain))
    return out


def report_frames(ch, kind=None):
    """Any v4 meter take: the frames (v4_frames), which meter (frame_kind, or kind "fn" / "nam" when the field-7 pattern
    does not say), its report -> the report's dict (fn: per record), or None (no signal)."""
    got = v4_frames(ch)
    if got is None:
        print("no meter signal (the metered block must be the last processing on the way to USB 1)")
        return None
    v, gain, fit = got
    kind = kind or frame_kind(v)
    if kind is None:
        print(f"{len(v)} meter frames, but field 7 fits neither meter (fn_meter: a multiple of 8; nam_floor5m: guards "
              f"set): say which with --kind fn|nam")
        return None
    return (report_fn if kind == "fn" else report_nam)(v, gain, fit)


def _profile_frames(ch):
    x = np.round(ch * 32768).astype(np.int64)
    st = [i for i in range(len(x) - 16) if x[i] == x[i + 1] == 16384 and x[i + 2] == x[i + 3] < 0]
    if len(st) < 10:
        return None
    return np.array([[x[i + 2 * k] for k in range(8)] for i in st]) * np.array([1, -1, 1, -1, 1, -1, 1, -1])


def report_profile2(ch):
    """nam_floor5q: fields 1..7 = total, entry->jobs, jobs->layers, layers->head, head->mix, mix->end, pair loops."""
    f = _profile_frames(ch)
    if f is None:
        print("no profile signal (gain after the block must be 1)")
        return
    tot = np.median(f[:, 1]) * 8
    print(f"frames {len(f)}")
    for k, name in enumerate(["total", "setup (entry->jobs)", "jobs->layers (input)", "23 layers", "head",
                              "mix + output", "pair loops (core math)"], 1):
        c = np.median(f[:, k]) * 8
        print(f"  {name:24s} median {c:8,.0f} cycles  {c / tot:6.1%} of the call  {c / BLOCK:6.1%} of the DSP")


def report_cal(ch):
    """nam_floor5c: fields 1..6 = cfg + 1 (8 d + c), loop cycles, start -> done, polls after the loop, 0, sentinel."""
    f = _profile_frames(ch)
    if f is None:
        print("no calibration signal (gain after the block must be 1)")
        return
    dn = ["none", "taps -> SB (B3)", "weights -> LB (B0)", "write-back <- OUTBUF (B0)"]
    cn = ["reg add", "PM read LB (B0)", "DM read LB (B0)", "PM read SB (B3)", "DM read SB (B3)", "no loop", "no loop", "no loop"]
    base = {}
    print(f"frames {len(f)}")
    for d in range(4):
        for c in range(8):
            g = f[f[:, 1] == 8 * d + c + 1]
            if not len(g):
                continue
            lp, dn_, po, se = (np.median(g[:, k]) for k in (2, 3, 4, 6))
            if d == 0:
                base[c] = lp
            print(f"  d{d} {dn[d]:26s} c{c} {cn[c]:16s} n {len(g):4d}  loop {lp:6.0f} (+{lp - base.get(c, lp):5.0f}, min {g[:, 2].min():5d})"
                  f"  done {dn_:6.0f}  polls {po:5.0f}  sentinel {se:.0f}")


def report_profile(ch):
    """nam_floor5p: v4 framing; fields 1..7 = -total, +lwait, -fwait, +head, -end, +pump (cycles/8), -polls.
    Frames are found by their marker (field 0 = 16384, 16384) followed by a negative pair (field 1)."""
    x = np.round(ch * 32768).astype(np.int64)
    st = [i for i in range(len(x) - 16) if x[i] == x[i + 1] == 16384 and x[i + 2] == x[i + 3] < 0]
    if len(st) < 10:
        print("no profile signal (gain after the block must be 1: use a preset with nothing after NAM)")
        return
    f = np.array([[x[i + 2 * k] for k in range(8)] for i in st]) * np.array([1, -1, 1, -1, 1, -1, 1, -1])
    tot = np.median(f[:, 1]) * 8
    print(f"frames {len(f)}")
    for k, name in ((1, "total"), (2, "lwait (layer weights)"), (3, "fwait (far taps)"), (4, "head wait"),
                    (5, "end wait"), (6, "pump (all calls)")):
        c = np.median(f[:, k]) * 8
        print(f"  {name:24s} median {c:8,.0f} cycles  {c / tot:6.1%} of the call  {c / BLOCK:6.1%} of the DSP")
    print(f"  polls                    median {np.median(f[:, 7]):8,.0f}")
    w = sum(np.median(f[:, k]) * 8 for k in (2, 3, 4, 5))
    print(f"  waits together           {w:8,.0f} cycles ({w / tot:.1%}); the rest (compute + pump outside waits) {tot - w:,.0f}")

def main():
    argv = sys.argv[1:]
    if "--profile2" in argv:
        argv.remove("--profile2")
        report_profile2(channels(argv[0] if argv else "5", "ASIO")[0])
        return
    if "--cal" in argv:
        argv.remove("--cal")
        report_cal(channels(argv[0] if argv else "5", "ASIO")[0])
        return
    if "--profile" in argv:
        argv.remove("--profile")
        report_profile(channels(argv[0] if argv else "5", DEVICE)[0])
        return
    if "--v2" in argv:
        argv.remove("--v2")
        report_v2(channels(argv[0] if argv else "5", DEVICE)[0])
        return
    save = kind = None
    for opt in ("--save", "--kind"):
        if opt in argv:
            i = argv.index(opt)
            val = argv[i + 1]
            del argv[i:i + 2]
            save, kind = (val, kind) if opt == "--save" else (save, val)
    assert kind in (None, "fn", "nam"), "--kind fn | nam"
    device = DEVICE
    if "--device" in argv:
        i = argv.index("--device")
        device = argv[i + 1]
        del argv[i:i + 2]
    src = argv[0] if argv else "5"
    chs = np.load(src)[None] if str(src).endswith(".npy") else channels(src, device)
    if save:
        np.save(save, chs[0].astype(np.float32))
    if v4_frames(chs[0]) is not None:
        report_frames(chs[0], kind)
        return
    for k, ch in enumerate(chs):
        report(ch, "L" if k == 0 else "R")


if __name__ == "__main__":
    main()
