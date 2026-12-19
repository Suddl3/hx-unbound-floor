"""Metronome module status, read only: the status block metro_core writes every tick (metronome.STATUS, SDRAM) and the
tempo follower's words. The module is in the image (metronome.py) and installs itself from the Metronome setting:
there is nothing to load or hook from the PC. HX Edit closed (or its link bridge).

  metro_m4_ctl.py status     the status block (ticks, installed steps, the five sites' words, the tx pointer,
                             dest_saved, the refused / re-arm / foreign / chained / wait counters), then metro_data"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import metro_m4 as M  # noqa: E402
import metronome  # noqa: E402


def status_block(pk):
    """The status block as a dict; None before the module's first tick after APP_STARTED (no magic)."""
    n = len(metronome.STATUS_WORDS)
    st = dict(zip(metronome.STATUS_WORDS, struct.unpack(f"<{n}I", pk.read(metronome.STATUS, 4 * n))))
    return st if st["magic"] == metronome.STATUS_MAGIC else None


def follower(pk, st):
    return dict(zip(M.DATA, struct.unpack(f"<{len(M.DATA)}I", pk.read(st["metro_data"], 4 * len(M.DATA)))))


def show(st):
    s = st["state"]
    steps = [n for i, n in enumerate(metronome.STEPS) if st["mask"] >> i & 1]
    return (f"ticks {st['ticks']}, {'on' if s >> 8 & 0xFF else 'off'} (FS{(s >> 16 & 0xFF) + 1}), "
            f"installed {steps or 'nothing'}, click {'running' if s >> 24 else 'stopped'}\n"
            + "".join(f"  {n} {st[n]:#010x}\n" for n in metronome.STATUS_WORDS[4:]))


def main():
    if sys.argv[1:] != ["status"]:
        sys.exit(__doc__)
    import floor_poke
    import floor_peek
    with floor_poke.Poke() as p:
        pk = floor_peek.Peek(p.ctl)
        st = status_block(pk)
        if not st:
            sys.exit("no status block (not a metronome image, or before APP_STARTED)")
        print(show(st), follower(pk, st))


if __name__ == "__main__":
    main()
