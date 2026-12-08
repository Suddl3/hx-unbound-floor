"""A read-only stress run through HX Edit Unbound's link bridge, to catch a reply that stops short.

Session A's step 5 (2026-12-07) stopped on one reply to command 0x50 that came 16 of its 17 bytes, in the same
millisecond as a reply to HX Edit, after about 33,000 frames of a look; the 17th byte never came. This sends that same
small request, as fast as the Floor answers, while someone uses HX Edit and the Floor:

  - command 0x50 with seq 0x1400 sets the screen mirror's peek window to SDRAM 0x28000000 (floor_peek.py's window,
    without reading the frame): a firmware pointer, no SDRAM write. Its reply is the same 9-byte body as the one that
    stopped short. At the end, seq 0 puts the window back on the screen.
  - With the nudge (hx_ctl.NUDGE, the default) a reply that stalls part way gets one window update, as HX Edit sends
    after every read; the summary counts the stalls and whether the rest then came.
  - --no-nudge (HX_LINK_NUDGE=0) lets a stall time out: the run stops there, and the error shows the bytes it had. Run
    with the proxy's HXU_PROXY_LOG_FRAMES=2 for the frames' bytes too.
  - A reply that is not for the request just sent (hx_ctl.MixedReply) stops the run with its bytes. The first live run
    (2026-12-07) stopped this way after 5,881 requests in 9 s: the bridge-port firmware had wrapped our reply in one
    for HX Edit's request, sent in the same millisecond.

  python bridge_stress.py [--seconds 300] [--no-nudge] [--timeout 5] [--json]

Needs HX Edit open through the test launch with the proxy (HX_LINK=pipe is set here unless HX_LINK says otherwise).
"""
import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "hx"))

CMD_PEEK = 0x50
WINDOW_SEQ = 0x1400                 # peek window at 0x28000000 (seq << 17): 3-byte seq, so a 9-byte reply body
SCREEN_SEQ = 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seconds", type=float, default=300.0)
    ap.add_argument("--no-nudge", action="store_true", help="let a stalled reply time out (HX_LINK_NUDGE=0)")
    ap.add_argument("--timeout", type=float, default=5.0)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    os.environ.setdefault("HX_LINK", "pipe")
    if a.no_nudge:
        os.environ["HX_LINK_NUDGE"] = "0"
    import usb_backend  # noqa: F401  (libusb on Windows, for HX_LINK=usb)
    import hx_ctl
    if a.no_nudge:
        hx_ctl.NUDGE = 0.0

    ctl = hx_ctl.HxCtl(pid=0x4248, timeout=a.timeout)       # (the Floor on USB, as floor_peek opens it)
    ed = ctl.ed
    lat, error, n = [], None, 0
    start = last = time.monotonic()
    try:
        while time.monotonic() - start < a.seconds:
            ed.seq = (WINDOW_SEQ - 1) & 0xFFFF
            t = time.monotonic()
            try:
                r = ed.request(CMD_PEEK, timeout=a.timeout)
            except Exception as e:      # noqa: BLE001  (the run stops at the first trouble, with what it was)
                error = "%s: %s" % (type(e).__name__, e)
                break
            lat.append(time.monotonic() - t)
            n += 1
            if r != 0:
                error = "unexpected reply %r (a build without the 0x50 command?)" % (r,)
                break
            if time.monotonic() - last >= 10:
                last = time.monotonic()
                sys.stderr.write("%5.0f s: %d requests, slowest %.0f ms, %d stalls\n"
                                 % (last - start, n, 1000 * max(lat), len(hx_ctl.NUDGES)))
    finally:
        # (the window back on the screen, also after a stop: a mixed reply leaves the stream in step; after a stall the
        # stream is mid-message and this fails, and --seconds 0 does it later)
        ed.seq = (SCREEN_SEQ - 1) & 0xFFFF
        try:
            ed.request(CMD_PEEK, timeout=a.timeout)
            reset = True
        except Exception as e:          # noqa: BLE001
            reset = "%s: %s" % (type(e).__name__, e)
        try:
            ctl.close()
        except Exception:               # noqa: BLE001
            pass
    took = time.monotonic() - start
    lat.sort()
    out = {
        "event": "stress",
        "link": getattr(ctl, "link_kind", None),
        "seconds": round(took, 1),
        "requests": n,
        "per_second": round(n / took, 1) if took else 0,
        "ms_median": round(1000 * lat[len(lat) // 2], 1) if lat else None,
        "ms_p99": round(1000 * lat[int(len(lat) * 0.99)], 1) if lat else None,
        "ms_slowest": round(1000 * lat[-1], 1) if lat else None,
        "nudge": hx_ctl.NUDGE,
        "stalls": hx_ctl.NUDGES,
        "error": error,
        "window_back": reset,
        "pass": error is None and reset is True and all(s.get("rest_came") for s in hx_ctl.NUDGES),
    }
    if a.json:
        print(json.dumps(out))
    else:
        print("%s: %d requests in %.0f s (%.0f/s), median %s ms, p99 %s ms, slowest %s ms; %d stalls%s%s"
              % ("PASS" if out["pass"] else "STOP", n, took, out["per_second"], out["ms_median"], out["ms_p99"],
                 out["ms_slowest"], len(out["stalls"]),
                 " (rest came after the window update: %d)" % sum(1 for s in out["stalls"] if s.get("rest_came"))
                 if out["stalls"] else "", "; " + error if error else ""))
    return 0 if out["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
