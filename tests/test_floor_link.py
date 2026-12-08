"""The Floor tools' link choice and HX Edit Unbound's link bridge (helix-floor/floor/auto/hx/hx_link.py, hx_ctl.HxCtl).

No Floor, no USB: tests/floor_link_sim.py plays the Floor behind the bridge's pipe (a named pipe on Windows, an AF_UNIX
socket on Linux), with HX Edit's own frames and another bridge host's going by all the while. The direct USB link is a
stand-in that records how it was opened."""
import os
import struct
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
AUTO = ROOT / "helix-floor/floor/auto"
sys.path[:0] = [str(AUTO), str(AUTO / "hx"), str(Path(__file__).resolve().parent)]
pytest.importorskip("msgpack")

import hx_ctl  # noqa: E402
import hx_link  # noqa: E402
import floor_link_sim as sim  # noqa: E402

hxu = hx_ctl.hxu


@pytest.fixture(autouse=True)
def no_streams_left():
    yield
    hx_ctl._STREAMS.clear()


@pytest.fixture
def bridge(monkeypatch):
    """make(**SimFloor options) -> a simulated Floor whose pipe HXU_LINK_PIPE names."""
    made = []

    def make(**kw):
        f = sim.SimFloor(**kw)
        made.append(f)
        monkeypatch.setenv("HXU_LINK_PIPE", f.name)
        return f
    yield make
    for f in made:
        f.close()


class Usb:
    """hx_dfu_reboot.UsbLink's stand-in: records the arguments; no Floor on USB, as UsbLink says it."""
    opened = []

    def __init__(self, pid, timeout_ms, verbose):
        Usb.opened.append((pid, timeout_ms, verbose))
        raise SystemExit("error: no 0e41:4248 device found (is the unit on and running its normal firmware?)")


@pytest.fixture
def usb(monkeypatch):
    Usb.opened = []
    monkeypatch.setattr(hxu, "UsbLink", Usb)
    return Usb


def fins(frames, host):
    return [f for f in frames if f["src"] == host and f["flags"] is not None and f["flags"] & sim.F_FIN]


# ---- the choice -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("env, there, kind", [
    ({}, False, "usb"),                         # unset: auto
    ({}, True, "bridge"),
    ({"HX_LINK": "auto"}, True, "bridge"),
    ({"HX_LINK": "AUTO"}, False, "usb"),
    ({"HX_LINK": "usb"}, True, "usb"),          # usb: never the bridge, even with its pipe there
    ({"HX_LINK": "pipe"}, False, "bridge"),     # pipe: never USB, even without the pipe (opening it says so)
    ({"HX_LINK": "pipe"}, True, "bridge"),
])
def test_choice(env, there, kind):
    seen = []
    got = hx_link.choose(env, exists=lambda name: seen.append(name) or there)
    assert got.kind == kind
    if kind == "bridge":
        assert got.pipe == hx_link.PIPE and got.host == 0x10F0
    if env.get("HX_LINK", "auto").lower() == "auto":
        assert seen == [hx_link.PIPE], "auto looks for the pipe"


def test_choice_settings():
    got = hx_link.choose({"HX_LINK": "pipe", "HXU_LINK_PIPE": "/tmp/x.sock", "HX_LINK_HOST": "0x10F3"})
    assert got == hx_link.Choice("bridge", "/tmp/x.sock", 0x10F3)
    for bad in ({"HX_LINK": "wifi"}, {"HX_LINK_HOST": "0x1001"}, {"HX_LINK_HOST": "0x10F4"}, {"HX_LINK_HOST": "ten"}):
        with pytest.raises(hx_link.LinkSettingError):
            hx_link.choose(bad, exists=lambda name: True)


def test_pipe_exists_without_connecting(bridge, tmp_path):
    f = bridge()
    assert hx_link.pipe_exists(f.name)
    assert f.clients == 0, "looking for the pipe does not take the proxy's one client slot"
    assert not hx_link.pipe_exists(r"\\.\pipe\hxu-test-nobody-" + os.urandom(4).hex())
    assert not hx_link.pipe_exists(str(tmp_path / "nobody.sock"))


# ---- the bridge -------------------------------------------------------------------------------------------------------------

def test_editor_stream_only_through_the_bridge(bridge, usb):
    f = bridge()
    with hx_ctl.HxCtl(pid=0x4248, timeout=5.0) as hx:              # HX_LINK unset: the pipe is there, so the bridge
        assert hx.link_kind == "bridge" and hx.nf is None
        for _ in range(5):
            assert hx.current()["name"] == "Sim"
        info = hx.ed.request(0x4F)
        assert info[b"feat"] == [b"sim"]
        with pytest.raises(hx_ctl.NotOnBridge, match="librarian"):
            hx.preset_list(setlist=0)
        with pytest.raises(hx_ctl.NotOnBridge, match="0x14"):
            hx.select(3, setlist=0)
    assert usb.opened == [], "no USB"
    out = f.bridge_frames()
    assert {x["src"] for x in out} == {0x10F0}
    assert {x["dst"] for x in out} == {0x3F1}, "the bridge port only: no notify stream, no librarian"
    syns = [x for x in out if x["flags"] is not None and x["flags"] & sim.F_SYN]
    assert len(syns) == 1 and out[0] is not None and out[0]["type"] == 2
    assert len(fins(out, 0x10F0)) == 1, "closed with a FIN"
    assert f.commands == [0x17] * 5 + [0x4F], "the refused ones never left the PC"


def test_bridge_host_setting(bridge, monkeypatch):
    f = bridge()
    monkeypatch.setenv("HX_LINK", "pipe")
    monkeypatch.setenv("HX_LINK_HOST", "0x10F2")
    with hx_ctl.HxCtl(timeout=5.0) as hx:
        hx.current()
    assert {x["src"] for x in f.bridge_frames()} == {0x10F2}


def test_no_bridge_port(bridge, usb, monkeypatch):
    """A Floor without NAM_BRIDGE_PORT: the SYN to 0x03F1 goes unanswered. In about 1.5 s: a FIN, then NoBridgePort."""
    f = bridge(bridge_port=False)
    monkeypatch.setenv("HX_LINK", "pipe")
    t0 = time.monotonic()
    with pytest.raises(hx_link.NoBridgePort, match="no bridge port") as got:
        hx_ctl.HxCtl(pid=0x4248, timeout=10.0)
    took = time.monotonic() - t0
    assert hx_link.SYN_WAIT <= took < hx_link.SYN_WAIT + 1.5, took
    assert got.value.why == "no-bridge-port" and isinstance(got.value, hxu.ProtocolError)
    end = time.monotonic() + 2
    while not fins(f.bridge_frames(), 0x10F0) and time.monotonic() < end:     # (the simulator's thread gets it)
        time.sleep(0.02)
    out = f.bridge_frames()
    assert [x["flags"] & (sim.F_SYN | sim.F_FIN) for x in out if x["flags"] is not None] == [sim.F_SYN, sim.F_FIN], \
        "one SYN (no retry), then a FIN for the half-open stream"
    assert usb.opened == [] and hx_ctl._STREAMS == []
    # and the pipe is free again: the next client gets in
    f.bridge_port = True
    with hx_ctl.HxCtl(timeout=5.0) as hx:
        assert hx.current()["preset"] == 3


def test_pipe_asked_for_but_not_there(usb, monkeypatch):
    monkeypatch.setenv("HX_LINK", "pipe")
    with pytest.raises(hx_link.BridgeGone) as got:
        hx_ctl.HxCtl(pid=0x4248)
    assert got.value.why == "bridge-gone" and "No link through HX Edit" in str(got.value)
    assert usb.opened == [], "HX_LINK=pipe never falls back to USB"


def test_bridge_busy_from_the_connector():
    error = OSError(231, "All pipe instances are busy")
    error.winerror = hx_link.ERROR_PIPE_BUSY

    def connect(name):
        raise error
    with pytest.raises(hx_link.BridgeBusy) as got:
        hx_link.PipeLink("pipe", connect=connect)
    assert got.value.why == "bridge-busy"


@pytest.mark.skipif(os.name != "nt", reason="a single-instance Windows pipe, as the proxy makes it")
def test_bridge_busy_on_a_real_pipe(monkeypatch):
    """The proxy's pipe takes one client (nMaxInstances 1): a second gets BridgeBusy in about 2 s, not multiprocessing's
    20 s."""
    import _winapi
    import uuid
    name = r"\\.\pipe\hxu-test-busy-" + uuid.uuid4().hex
    server = _winapi.CreateNamedPipe(name, _winapi.PIPE_ACCESS_DUPLEX,
                                     _winapi.PIPE_TYPE_MESSAGE | _winapi.PIPE_READMODE_MESSAGE | _winapi.PIPE_WAIT,
                                     1, 1 << 16, 1 << 16, 0, _winapi.NULL)
    try:
        first = hx_link.connect_pipe(name)
        t0 = time.monotonic()
        with pytest.raises(hx_link.BridgeBusy):
            hx_link.PipeLink(name)
        assert time.monotonic() - t0 < hx_link.CONNECT_WAIT + 1.0
        first.close()
    finally:
        _winapi.CloseHandle(server)


def test_bridge_gone_mid_run(bridge, monkeypatch):
    """HX Edit closed while the tool runs: the proxy's pipe ends. The next request says so plainly."""
    f = bridge(die_after=2)
    monkeypatch.setenv("HX_LINK", "pipe")
    hx = hx_ctl.HxCtl(timeout=5.0)
    hx.ed.request(0x50)                         # peeks: not counted
    with pytest.raises(hx_link.BridgeGone, match="closed") as got:
        for _ in range(4):
            hx.ed.seq = 0xC000 - 1              # a poke pointer write, seq 0xC000
            hx.ed.request(0x50)
    assert got.value.why == "bridge-gone"
    hx.close()                                  # closing after it is quiet


def test_a_stalled_reply_gets_a_window_update(bridge, monkeypatch):
    """A reply that stops one byte short (session A's step 5): after hx_ctl.NUDGE seconds the client takes what it has
    and sends a window update, as HX Edit does after every read; a Floor that was waiting for one sends the rest."""
    f = bridge(hold_cmd=sim.CMD_PEEK)
    monkeypatch.setenv("HX_LINK", "pipe")
    monkeypatch.setattr(hx_ctl, "NUDGE", 0.2)
    monkeypatch.setattr(hx_ctl, "NUDGES", [])
    hx = hx_ctl.HxCtl(timeout=3.0)
    t = time.monotonic()
    hx.ed.request(0x50)
    assert time.monotonic() - t < 2.0
    assert f.held == "sent"
    assert len(hx_ctl.NUDGES) == 1 and hx_ctl.NUDGES[0]["rest_came"] and hx_ctl.NUDGES[0]["what"] == "message body"
    hx.ed.request(0x50)                         # and the stream goes on in step
    assert len(hx_ctl.NUDGES) == 1
    hx.close()


def test_a_stalled_reply_without_the_nudge_says_what_it_has(bridge, monkeypatch):
    """HX_LINK_NUDGE=0 (to catch the stall itself): the timeout names how far the reply got and shows its bytes."""
    f = bridge(hold_cmd=sim.CMD_PEEK)
    monkeypatch.setenv("HX_LINK", "pipe")
    monkeypatch.setattr(hx_ctl, "NUDGE", 0.0)
    hx = hx_ctl.HxCtl(timeout=1.0)
    with pytest.raises(hxu.ProtocolError, match=r"message body \((\d+) of \d+ bytes\): [0-9a-f]+$"):
        hx.ed.request(0x50)
    assert f.held == "holding"
    hx.close()


def test_bridge_stress_counts_a_stall_that_the_nudge_ends(bridge, monkeypatch, capsys):
    """bridge_stress.py: the same small 0x50 request flat out; a reply held one byte short is nudged and the run passes,
    with the stall in its summary, and the peek window goes back to the screen at the end."""
    import bridge_stress
    f = bridge(hold_cmd=sim.CMD_PEEK)
    monkeypatch.setattr(hx_ctl, "NUDGE", 0.2)
    monkeypatch.setattr(hx_ctl, "NUDGES", [])
    monkeypatch.setenv("HX_LINK", "pipe")      # (main sets it when unset; monkeypatch puts it back)
    assert bridge_stress.main(["--seconds", "1", "--json"]) == 0
    out = __import__("json").loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["link"] == "bridge" and out["requests"] > 5 and out["error"] is None
    assert len(out["stalls"]) == 1 and out["stalls"][0]["rest_came"]
    assert f.peek == 0                          # the window back on the screen


def test_bridge_stress_without_the_nudge_stops_with_the_bytes(bridge, monkeypatch, capsys):
    import bridge_stress
    bridge(hold_cmd=sim.CMD_PEEK)
    monkeypatch.setattr(hx_ctl, "NUDGES", [])
    monkeypatch.setattr(hx_ctl, "NUDGE", hx_ctl.NUDGE)
    monkeypatch.setenv("HX_LINK", "pipe")
    monkeypatch.setenv("HX_LINK_NUDGE", "0")    # (main sets it for --no-nudge; monkeypatch puts it back)
    assert bridge_stress.main(["--seconds", "5", "--no-nudge", "--timeout", "1", "--json"]) == 1
    out = __import__("json").loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["requests"] == 0 and "message body" in out["error"] and out["stalls"] == []


def test_a_mixed_reply_is_refused(bridge, monkeypatch):
    """Through the bridge, a reply for another request (the stress run's: ours wrapped in one for HX Edit's 0x040f) is
    refused with its bytes, never used; the stream stays in step."""
    bridge(mix_cmd=sim.CMD_PEEK)
    monkeypatch.setenv("HX_LINK", "pipe")
    hx = hx_ctl.HxCtl(timeout=3.0)
    with pytest.raises(hx_ctl.MixedReply, match=r"reply is for request 1039, not \d+: 8366cd040f"):
        hx.ed.request(0x50)
    assert hx.ed.request(0x50) == 0
    hx.close()


def test_bridge_stress_stops_on_a_mixed_reply_and_puts_the_window_back(bridge, monkeypatch, capsys):
    import bridge_stress
    f = bridge(mix_cmd=sim.CMD_PEEK)
    monkeypatch.setenv("HX_LINK", "pipe")
    assert bridge_stress.main(["--seconds", "5", "--json"]) == 1
    out = __import__("json").loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert out["requests"] == 0 and out["error"].startswith("MixedReply:") and out["window_back"] is True
    assert f.peek == 0


# ---- USB, as before ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("env", [{}, {"HX_LINK": "usb"}, {"HX_LINK": "auto"}])
def test_usb_as_before(usb, monkeypatch, env):
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(SystemExit, match="no 0e41:4248"):
        hx_ctl.HxCtl(pid=0x4248, timeout=10.0)
    assert usb.opened == [(0x4248, 10000, False)]


def test_usb_with_the_pipe_there_but_usb_asked(bridge, usb, monkeypatch):
    f = bridge()
    monkeypatch.setenv("HX_LINK", "usb")
    with pytest.raises(SystemExit):
        hx_ctl.HxCtl(pid=0x4248, timeout=10.0)
    assert usb.opened == [(0x4248, 10000, False)] and f.clients == 0


def test_usb_streams_unchanged():
    """The direct link still opens HX Edit's editor stream with SYN retries and the notify stream (not the bridge's)."""
    assert hx_ctl.EDITOR == dict(local=0x1000, remote=0x03ED, svc=6)
    assert hx_ctl.NOTIFY == dict(local=0x1002, remote=0x03F0, svc=4)
    import inspect
    src = inspect.getsource(hx_ctl.HxCtl.__init__)
    assert "Channel(self.link, verbose=verbose, timeout=timeout, **EDITOR)" in src
    assert "Channel(self.link, verbose=verbose, timeout=timeout, **NOTIFY)" in src


def test_frames_are_one_a_message():
    """What PipeLink sends is a whole transport frame, as the proxy wants it (one OUT transfer each)."""
    sent = []

    class Conn:
        def send_bytes(self, b):
            sent.append(b)

        def close(self):
            pass
    link = hx_link.PipeLink("x", connect=lambda name: Conn())
    st = hxu.Stream(link, 0x10F0, 0x03F1)
    st._send(hxu.F_SYN | hxu.F_HBREQ, what="SYN")
    assert len(sent) == 1
    w0, w1 = struct.unpack_from("<II", sent[0])
    assert w0 >> 28 == 2 and w1 == 0x10F0 | 0x3F1 << 16 and len(sent[0]) == 8 + (w0 & 0xFFFF)
