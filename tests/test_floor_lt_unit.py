"""The Floor tools pick the connected unit by HX_PID or the one HX device found (Floor 0x4248, LT 0x424A,
Stomp), and refuse to write when the selected unit is a Helix LT: the write stubs and card places have only been
checked on a Helix Floor. No Floor or USB here; fake devices only."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
AUTO = ROOT / "helix-floor/floor/auto"
FLOOR = ROOT / "helix-floor/floor"
sys.path[:0] = [str(AUTO), str(AUTO / "hx"), str(FLOOR)]
pytest.importorskip("msgpack")

import hx_ctl  # noqa: E402
import hx_dfu_reboot as hxu  # noqa: E402
import floor_emmc  # noqa: E402
import floor_emmc_art as fea  # noqa: E402
import floor_input  # noqa: E402
import floor_look as fl  # noqa: E402
import floor_mirror  # noqa: E402
import floor_peek  # noqa: E402
import floor_poke  # noqa: E402


# ---- pid resolution (hx_dfu_reboot.resolve_pid) -----------------------------------------------------------------------

@pytest.mark.parametrize("found, want", [
    ([0x4248], 0x4248),                          # the Floor, as before
    ([0x424A], 0x424A),                          # the LT
    ([0x4246], 0x4246),                          # Stomp
    ([0x4253], 0x4253),                          # Stomp XL
    ([0x9999, 0x424A], 0x424A),                  # other Line 6 devices are not editor devices
])
def test_resolve_pid_the_one_connected(found, want):
    assert hxu.resolve_pid(found=found, env={}) == want


def test_resolve_pid_several_is_an_error():
    with pytest.raises(SystemExit, match=r"several Line 6 devices \(4248, 424a\); pick one with --pid or HX_PID"):
        hxu.resolve_pid(found=[0x4248, 0x424A], env={})


def test_resolve_pid_none_found_is_an_error():
    with pytest.raises(SystemExit, match="no Line 6 HX device found"):
        hxu.resolve_pid(found=[], env={})
    with pytest.raises(SystemExit, match="no Line 6 HX device found"):
        hxu.resolve_pid(found=[0x9999], env={})


@pytest.mark.parametrize("raw, want", [("0x424A", 0x424A), ("0x4248", 0x4248), ("424a", 0x424A)])
def test_resolve_pid_hx_pid_overrides_the_search(raw, want):
    assert hxu.resolve_pid(found=[0x4248], env={"HX_PID": raw}) == want


@pytest.mark.parametrize("raw", ["banana", "0x12345", "-1"])
def test_resolve_pid_hx_pid_must_be_a_pid(raw):
    with pytest.raises(SystemExit, match="HX_PID"):
        hxu.resolve_pid(found=[0x424A], env={"HX_PID": raw})


def test_resolve_pid_explicit_pid_is_untouched():
    """HxCtl(pid=0x4248) keeps meaning the Floor: neither HX_PID nor a found LT changes it."""
    assert hxu.resolve_pid(0x4248, found=[0x424A], env={"HX_PID": "0x424A"}) == 0x4248
    assert hxu.resolve_pid(0x4246, found=[], env={}) == 0x4246


# ---- tool defaults ----------------------------------------------------------------------------------------------------

class FakeCtl:
    """hx_ctl.HxCtl's stand-in: records how it was opened."""
    opened = []

    def __init__(self, **kw):
        FakeCtl.opened.append(kw)
        self.link_kind = "usb"

        class Ed:
            @staticmethod
            def idle(seconds):
                pass
        self.ed = Ed()

    def close(self):
        pass


def test_tool_defaults_open_no_pid(monkeypatch):
    """Poke/Peek/Mirror/Input default to pid=None (the one connected HX); an explicit pid still goes through."""
    monkeypatch.setattr(hx_ctl, "HxCtl", FakeCtl)
    FakeCtl.opened = []
    floor_poke.Poke().close()
    floor_peek.Peek()
    floor_mirror.Mirror()
    floor_input.Input()
    floor_poke.Poke(pid=0x4248).close()
    assert [kw.get("pid") for kw in FakeCtl.opened] == [None, None, None, None, 0x4248]


class CtlPid:
    link_kind = "usb"

    def __init__(self, pid):
        self.pid = pid


def test_poke_unit_pid_sources(monkeypatch):
    assert floor_poke.Poke(ctl=CtlPid(0x424A)).unit_pid() == 0x424A
    assert floor_poke.unit_pid(SimpleNamespace(pid=0x4248)) == 0x4248
    assert floor_poke.unit_pid(SimpleNamespace(ctl=SimpleNamespace(pid=0x424A))) == 0x424A
    assert floor_poke.unit_pid(SimpleNamespace(ctl=SimpleNamespace(link=SimpleNamespace(pid=0x424A)))) == 0x424A
    assert floor_poke.unit_pid(SimpleNamespace(ctl=SimpleNamespace(link=SimpleNamespace(dev=SimpleNamespace(idProduct=0x424A))))) == 0x424A
    monkeypatch.setenv("HX_PID", "0x424a")
    assert floor_poke.unit_pid(SimpleNamespace()) == 0x424A


# ---- writes on an LT are refused --------------------------------------------------------------------------------------

def test_reject_lt_write():
    with pytest.raises(SystemExit, match="Helix LT"):
        floor_poke.reject_lt_write(SimpleNamespace(pid=0x424A), "sending")
    floor_poke.reject_lt_write(SimpleNamespace(pid=0x4248), "sending")
    floor_poke.reject_lt_write(SimpleNamespace(), "sending")        # unknown (bridge without HX_PID): as before


class FakePoke:
    def __init__(self, pid):
        self.pid = pid
        self.enabled = self.closed = False

    def enable_bulk(self):
        self.enabled = True

    def close(self):
        self.closed = True


def test_floor_look_connect_bulk_refuses_lt_before_enable(monkeypatch):
    p = FakePoke(0x424A)
    monkeypatch.setattr(fl, "PACE", None)
    monkeypatch.setattr(fl, "choose", lambda: SimpleNamespace(kind="usb"))
    monkeypatch.setattr(fl.fea.floor_poke, "Poke", lambda *a, **k: p)
    with pytest.raises(SystemExit, match="Helix LT"):
        fl.connect()
    assert not p.enabled and p.closed

    p = FakePoke(0x4248)
    monkeypatch.setattr(fl.fea.floor_poke, "Poke", lambda *a, **k: p)
    assert fl.connect() is p and p.enabled and not p.closed


def test_floor_look_live_connect_refuses_lt(monkeypatch):
    p = FakePoke(0x424A)
    monkeypatch.setattr(fl, "PACE", None)
    monkeypatch.setattr(fl, "choose", lambda: SimpleNamespace(kind="usb"))
    monkeypatch.setattr(fl.fea.floor_poke, "Poke", lambda *a, **k: p)
    with pytest.raises(SystemExit, match="Helix LT"):
        fl.live_connect(None)
    assert p.closed


def test_floor_look_backfill_refuses_lt_before_enable():
    p = FakePoke(0x424A)
    with pytest.raises(SystemExit, match="Helix LT"):
        fl._backfill(p, {"store": True, "manifest_state": "none"}, {}, b"", b"")
    assert not p.enabled


def test_floor_emmc_write_refuses_lt():
    with pytest.raises(SystemExit, match="Helix LT"):
        floor_emmc.write(SimpleNamespace(pid=0x424A), 0x400000, bytes(512))
    with pytest.raises(SystemExit, match="Helix LT"):
        floor_emmc.write_many(SimpleNamespace(pid=0x424A), [(0x400000, bytes(512))])


def test_poke_enable_bulk_refuses_lt():
    p = floor_poke.Poke(ctl=CtlPid(0x424A))
    with pytest.raises(SystemExit, match="Helix LT"):
        p.enable_bulk()


def test_floor_emmc_art_refuses_lt(monkeypatch):
    class Ctx(FakePoke):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            self.close()
    p = Ctx(0x424A)
    monkeypatch.setattr(fea.floor_poke, "Poke", lambda *a, **k: p)
    with pytest.raises(SystemExit, match="Helix LT"):
        fea.erase()
    assert not p.enabled and p.closed
