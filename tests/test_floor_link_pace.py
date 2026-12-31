"""Paced writes through HX Edit Unbound's link bridge (hx_link.Pacer, floor_poke.Poke, floor_look.py --pace / HX_LINK_PACE):
after each write request a pause of took * (1 - duty) / duty, so HX Edit's requests get the Floor's one command queue
between ours. Reads are not paced. Default: 0.5 on the bridge, 1 (no pause) on USB.

A fake clock for the arithmetic; then a whole send through the simulated bridge (tests/floor_link_sim.py), whose Floor
holds each write request a few ms as an eMMC write would, with the gaps measured where the Floor sees them."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_floor_link_look import World, world, fl, finished_like_one_send, only_the_bridge  # noqa: E402,F401
import hx_link  # noqa: E402

SLOTS = {"21": {"ident": "small_blackface_combo"}}


# ---- the arithmetic -------------------------------------------------------------------------------------------------------

class Clock:
    def __init__(self):
        self.t, self.slept = 0.0, []

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += s


@pytest.mark.parametrize("duty, gap", [(0.5, 0.010), (0.25, 0.030), (0.8, 0.0025), (1.0, None)])
def test_the_pause_after_a_write(duty, gap):
    clock = Clock()
    pacer = hx_link.Pacer(duty, sleep=clock.sleep, clock=clock)

    def write():                                # a request that takes 10 ms
        clock.t += 0.010
        return "reply"
    for _ in range(3):
        assert pacer.request(write) == "reply"
    if gap is None:
        assert clock.slept == [] and pacer.count == 0 and pacer.paused == 0
    else:
        assert clock.slept == pytest.approx([gap] * 3) and pacer.paused == pytest.approx(3 * gap)
        assert clock.t == pytest.approx(3 * 0.010 / duty), "the writes hold the queue for `duty` of the time"


def test_a_failed_write_is_not_paced():
    clock = Clock()
    pacer = hx_link.Pacer(0.5, sleep=clock.sleep, clock=clock)

    def lost():
        raise hx_link.BridgeGone("gone")
    with pytest.raises(hx_link.BridgeGone):
        pacer.request(lost)
    assert clock.slept == []


@pytest.mark.parametrize("kind, given, env, want", [
    ("bridge", None, {}, 0.5),
    ("usb", None, {}, 1.0),
    ("bridge", None, {"HX_LINK_PACE": "0.3"}, 0.3),
    ("usb", None, {"HX_LINK_PACE": "0.5"}, 0.5),          # the env overrides either default
    ("bridge", "1", {"HX_LINK_PACE": "0.3"}, 1.0),        # --pace over the env
    ("bridge", None, {"HX_LINK_PACE": ""}, 0.5),
])
def test_duty(kind, given, env, want):
    assert hx_link.pace_duty(kind, given, env) == want


@pytest.mark.parametrize("bad", ["0", "-0.5", "1.5", "fast", "nan"])
def test_bad_duty(bad):
    with pytest.raises(hx_link.LinkSettingError):
        hx_link.pace_duty("bridge", bad, {})


# ---- a whole send ---------------------------------------------------------------------------------------------------------

@pytest.fixture
def pacers(monkeypatch):
    """The Pokes floor_look makes, to read their pacers afterwards."""
    made = []
    real = fl.fea.floor_poke.Poke

    class Recorded(real):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            made.append(self)
    return made, Recorded


def measured_gaps(f, duty):
    """For each write request the Floor took: (how long it held the request, the time until the next request)."""
    pokes = sorted(f.pokes)
    out = []
    for (t_in, t_out, kind), nxt in zip(pokes, pokes[1:]):
        if kind == "write":
            out.append((t_out - t_in, nxt[0] - t_out))
    return out


def test_a_paced_send_through_the_bridge(world, pacers, monkeypatch):
    """The whole send through the bridge at the default duty, the Floor holding each write request 2 ms. Every write
    request is followed by a pause of at least took * (1 - duty) / duty before the next request reaches the Floor."""
    made, Recorded = pacers
    duty = 0.5
    f = world.bridge(write_delay=0.002)
    monkeypatch.setattr(fl.fea.floor_poke, "Poke", Recorded)
    code, events = world.run("send", "--input", world.input(SLOTS), "--record", world.record, "--no-look-a")
    assert code == 0, events[-1]
    start = next(e for e in events if e.get("phase") == "start")
    done = events[-1]
    assert done["event"] == "done" and done["link"] == "bridge" and start["pace"] == done["pace"] == duty
    finished_like_one_send(world, SLOTS)
    only_the_bridge(f)
    pacer = made[0].pacer
    assert len(made) == 1 and pacer.duty == duty
    writes = sum(1 for _, _, kind in f.pokes if kind == "write")
    gaps = measured_gaps(f, duty)
    assert writes > 100 and len(gaps) == writes - (f.pokes[-1][2] == "write")
    assert pacer.count == writes, "a pause after every write request, and only after those"
    assert all(gap == pytest.approx(took * (1 - duty) / duty) for took, gap in pacer.gaps)
    short = [(held, gap) for held, gap in gaps if gap < held * (1 - duty) / duty]
    assert not short, "the Floor saw a request sooner than the pause allows: %s" % short[:5]
    assert done["paused"] == pytest.approx(pacer.paused, abs=0.1) and pacer.paused >= writes * 0.002 * (1 - duty) / duty


@pytest.mark.parametrize("args, env, duty", [((), {}, 0.5), (("--pace", "0.25"), {}, 0.25), ((), {"HX_LINK_PACE": "0.8"}, 0.8),
                                             (("--pace", "0.4"), {"HX_LINK_PACE": "0.8"}, 0.4), ((), {"HX_LINK_PACE": "1"}, 1.0)])
def test_the_duty_a_send_takes(world, pacers, monkeypatch, args, env, duty):
    """--pace, else HX_LINK_PACE, else 0.5 on the bridge. (Cancelled before its first piece: the fast transfer's upload,
    byte by byte, is all it writes.)"""
    made, Recorded = pacers
    f = world.bridge(write_delay=0.001)
    monkeypatch.setattr(fl.fea.floor_poke, "Poke", Recorded)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(fl.Card, "refuse", lambda card, *a, **k: Path(world.record + ".cancel").write_text(""))
    code, events = world.run("send", "--input", world.input(SLOTS), "--record", world.record, "--no-look-a", *args)
    assert code == 2 and events[-1]["event"] == "cancelled" and events[-1]["link"] == "bridge"
    assert next(e for e in events if e.get("phase") == "start")["pace"] == duty
    pacer = made[0].pacer
    writes = sum(1 for _, _, kind in f.pokes if kind == "write")
    assert pacer.duty == duty and writes > 100
    assert pacer.count == (0 if duty == 1 else writes)
    short = [(held, gap) for held, gap in measured_gaps(f, duty) if gap < held * (1 - duty) / duty]
    assert not short, short[:5]


def test_reads_are_not_paced(world, pacers, monkeypatch):
    """status reads the eMMC through the poke when the firmware has no identify query: its stub writes are paced, its peek
    window is not."""
    made, Recorded = pacers
    world.usb()
    assert world.send(SLOTS)[0] == 0
    f = world.bridge()
    monkeypatch.setattr(fl.fea.floor_poke, "Poke", Recorded)
    monkeypatch.setattr(world.floor, "identify", False)
    code, events = world.run("status", "--record", world.record)
    assert code == 0 and events[-1]["via"] == "emmc", events[-1]
    peeks = [p for p in f.pokes if p[2] == "peek"]
    writes = [p for p in f.pokes if p[2] == "write"]
    assert peeks and made[0].pacer.count == len(writes)


def test_usb_is_not_paced_by_default(world):
    world.usb()
    code, events = world.send(SLOTS)
    assert code == 0 and events[-1]["pace"] == 1.0 and events[-1]["paused"] == 0 and events[-1]["link"] == "usb"


def test_bad_pace(world):
    world.usb()
    for args in (("--pace", "2"), ("--pace",)):
        code, events = world.run("send", "--input", world.input(SLOTS), "--record", world.record, *args)
        assert code == 1 and events[-1]["why"] == "error" and "pace" in events[-1]["message"]
        assert not world.floor.writes


def test_the_bridge_gone_during_a_pause(world, monkeypatch):
    """HX Edit closed while a paced send pauses (the pause keeps reading the pipe): bridge-gone."""
    f = world.bridge(die_after=60, write_delay=0.002)       # (in the fast transfer's upload: a pause after each byte)
    code, events = world.send(SLOTS)
    assert code == 1 and events[-1]["why"] == "bridge-gone" and events[-1]["link"] == "bridge"
    assert "no-developer-file" not in json.dumps(events), "a lost bridge, not a missing developer file"
    assert f.write_count == 60 and not world.floor.writes
