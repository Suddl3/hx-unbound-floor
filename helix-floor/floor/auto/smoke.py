"""Five-minute smoke test for a Floor after an install (soak.py is the overnight run for release candidates).

  smoke.py --discard-edits [--cold] [--tuner N]

It plays a 1 kHz tone at -12 dBFS out of the Floor's outputs for about 20 s in all (N = 10): turn the amp or monitors
down first. Close HX Edit (Unbound) first: its link bridge does not pass the editor channel's reads, and the test stops
before changing anything when it cannot read the current preset.

Checks, in order, and prints PASS/FAIL for each:
  boot     (--cold only) power-cycle through the smart plug (FLOOR_PLUG, plug.py), time until USB and MIDI answer
  control  the editor channel answers: current preset and two settings read back (no writes); with --cold they are
           read before the power cycle, so recover returns to the preset that was loaded before it
  audio    on the probe preset a tone into USB 3/4 comes back on USB 1/2
  tuner    the tuner opened and closed N times by MIDI CC68 (default 10, at least 1): sound comes back after every
           close (within 6 dB of the level before), and the Floor still answers a preset change
  recover  the preset that was loaded at the start is loaded again

The starting preset's unsaved edits are lost (the probe preset is loaded over them), so the test refuses to start
without --discard-edits. Nothing is written to the store or the settings, no footswitch or key is pressed, and the
preset is never saved. Whatever happens after the first preset change (a failed check, an error, Ctrl-C, also during
the --cold power cycle), the starting preset is loaded again before the test ends, and the tuner is closed if the last
CC68 sent was the open (later firmware may toggle on any CC68 value, so a close is never sent to a closed tuner).

Assumptions (environment variables to change them):
  SMOKE_PROBE   the probe preset's program number in its setlist (default 23): any preset whose input takes USB 3/4
  SMOKE_SETLIST the CC32 value that selects the probe preset's setlist (default 2 = USER 1)
  SMOKE_CHANNEL the Floor's MIDI channel, 1..16 (default 1)
  the tuner opens on CC68 127 and closes on CC68 0 (the Floor's MIDI default); the ASIO driver runs at 44.1 kHz
Exit code 0 when every check passes. A log goes to smoke_<time>.log next to this file."""
import datetime as dt
import os
import subprocess
import sys
import time

os.environ["SD_ENABLE_ASIO"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "hx"))
import usb_backend  # noqa: F401,E402  (libusb for hx_ctl's editor channel)
import midi  # noqa: E402
import probe  # noqa: E402

PROBE_PC = int(os.environ.get("SMOKE_PROBE", "23"))
SETLIST = int(os.environ.get("SMOKE_SETLIST", "2"))
CH = int(os.environ.get("SMOKE_CHANNEL", "1")) - 1
TUNER_CC = 68
HEARD = -40.0          # dBFS: the probe tone is heard
BACK_DB = 6.0          # after the tuner closes, within this of the level before it opened
TUNER_SETTING, TUNER_OUT_SETTING = 133, 85
LOG = os.path.join(HERE, dt.datetime.now().strftime("smoke_%Y%m%d_%H%M%S.log"))
results = []
tuner_open = False     # the last CC68 sent was the open: only then does the clean-up send the close


def log(*a):
    s = dt.datetime.now().strftime("%I:%M:%S %p ") + " ".join(map(str, a))
    print(s, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(s + "\n")


def result(name, ok, detail):
    results.append((name, ok))
    log(("PASS" if ok else "FAIL"), name + ":", detail)


def floor_on_usb():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-PnpDevice -PresentOnly | ? { $_.FriendlyName -eq 'Helix Floor' } | % Status"],
                       capture_output=True, text=True)
    return "OK" in r.stdout


def probe_pc(m):
    m.pc(PROBE_PC, ch=CH, setlist=SETLIST)


def cold_boot():
    """Power-cycle and wait until the Floor is on USB and answers a preset change with sound (up to 3 min)."""
    subprocess.run([sys.executable, os.path.join(HERE, "plug.py"), "cycle", "10"], check=True)
    t0 = time.time()
    time.sleep(15)
    while time.time() - t0 < 180:
        if floor_on_usb():
            try:
                m = midi.Midi()
                try:
                    probe_pc(m)
                    time.sleep(3)
                    if probe.level() > HEARD:
                        return time.time() - t0
                finally:
                    m.close()
            except Exception:
                pass
        time.sleep(5)
    return None


def control():
    """Read the current preset and two settings over the editor channel; returns (detail, current)."""
    import hx_ctl as hc
    t0 = time.perf_counter()
    with hc.HxCtl(pid=0x4248) as h:
        if getattr(h, "link_kind", "usb") != "usb":
            raise RuntimeError("HX Edit (Unbound) holds the Floor's USB: close it and run again")
        cur = h.current()
        trails = h.ed.request(0x18, {118: TUNER_SETTING})
        out = h.ed.request(0x18, {118: TUNER_OUT_SETTING})
    ms = (time.perf_counter() - t0) * 1000
    return (f"preset {cur['setlist']}/{cur['preset']} '{cur['name']}', tuner trails {trails}, tuner output {out}, "
            f"{ms:.0f} ms"), cur


def restore(cur):
    import hx_ctl as hc
    with hc.HxCtl(pid=0x4248) as h:
        now = h.select(cur["preset"], setlist=cur["setlist"])
    return now["preset"] == cur["preset"] and now["setlist"] == cur["setlist"], f"back on '{now['name']}'"


def tuner(m, on):
    global tuner_open
    if on:
        tuner_open = True      # set first: an open interrupted mid-send still gets its close
    m.cc(TUNER_CC, 127 if on else 0, ch=CH)
    tuner_open = on


def tuner_test(m, n):
    base = probe.level()
    result("audio", base > HEARD, f"probe tone {base:.1f} dBFS (heard above {HEARD:.0f})")
    worst, during = 0.0, []
    for k in range(n):
        tuner(m, True)
        time.sleep(0.6)
        during.append(probe.level(secs=0.8))
        tuner(m, False)
        time.sleep(0.8)
        after = probe.level(secs=0.8)
        worst = max(worst, base - after)
        if base - after > BACK_DB:
            result("tuner", False, f"close {k + 1}: sound {after:.1f} dBFS, {base - after:.1f} dB under before")
            return
    probe_pc(m)
    time.sleep(2)
    alive = probe.level() > HEARD
    result("tuner", alive, f"{n} open/close, sound back every time (worst {worst:.1f} dB down); level while "
                           f"open {min(during):.0f}..{max(during):.0f} dBFS; preset change "
                           + ("answered" if alive else "NOT answered"))


def finish():
    bad = [name for name, ok in results if not ok]
    log("SMOKE", "PASS" if not bad else "FAIL: " + ", ".join(bad), "| log", LOG)
    return 1 if bad else 0


def main(argv):
    cold = "--cold" in argv
    n = int(argv[argv.index("--tuner") + 1]) if "--tuner" in argv else 10
    if n < 1:
        print("--tuner takes 1 or more")
        return 2
    if not 0 <= CH <= 15:
        print("SMOKE_CHANNEL takes 1..16")
        return 2
    if "--discard-edits" not in argv:
        print("The starting preset's unsaved edits are lost (the probe preset is loaded over them).\n"
              "Save them first, then run again with --discard-edits.")
        return 2
    log("smoke test", "(cold boot)" if cold else "", f"tuner x{n}")
    log(f"about {2.2 * n:.0f} s of 1 kHz tone at -12 dBFS will play out of the Floor: turn the amp or monitors down")
    time.sleep(5)
    try:
        detail, cur = control()
        result("control", True, detail)
    except Exception as e:                                      # the editor channel did not answer: change nothing
        result("control", False, f"{e!r}; is HX Edit (Unbound) open? close it and run again")
        return finish()
    m = None
    try:                                                        # from the first preset change on (cold_boot makes one)
        if cold:
            secs = cold_boot()
            result("boot", secs is not None, f"{secs:.0f} s to sound" if secs else "no sound within 3 min")
            if secs is None:
                return finish()                                 # the finally below still puts the preset back
        m = midi.Midi()
        probe_pc(m)
        time.sleep(3)
        tuner_test(m, n)
    finally:                                                    # an error or Ctrl-C too: close the tuner, put the preset back
        if m is not None:
            if tuner_open:                                      # CC68 may toggle: close only a tuner this run opened
                try:
                    tuner(m, False)
                except Exception:
                    pass
            m.close()
        try:
            result("recover", *restore(cur))
        except Exception as e:
            result("recover", False, repr(e))
    return finish()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
