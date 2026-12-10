"""No test session can choose a real link, whatever runs on this PC (conftest.py): with a pipe named like HX Edit's real
link bridge there (HX Edit open with the bridge), nothing in a test chooses it, finds it, or connects to it, and USB
is refused until a test puts in its own stand-in."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

import conftest
import hx_ctl
import hx_link

AUTO = Path(__file__).resolve().parents[1] / "helix-floor" / "floor" / "auto"


@pytest.fixture
def real_pipe_there(monkeypatch):
    """As with HX Edit open: the real pipe's name listed among the PC's pipes."""
    listdir = os.listdir

    def with_real(path):
        if str(path).lower() == hx_link.PIPE_PREFIX.lower():
            return [hx_link.PIPE[len(hx_link.PIPE_PREFIX):]]
        return listdir(path)
    monkeypatch.setattr(hx_link.os, "listdir", with_real)
    monkeypatch.setattr(hx_link.os, "name", "nt")


def test_the_session_never_chooses_the_real_bridge(real_pipe_there):
    assert os.environ["HXU_LINK_PIPE"].lower() != hx_link.PIPE.lower()
    assert not any(os.environ.get(n) for n in conftest.LINK_SETTINGS)
    assert not hx_link.pipe_exists(hx_link.PIPE)
    assert hx_link.choose().kind == "usb"
    pipe = hx_link.choose(dict(os.environ, HX_LINK="pipe"))
    assert pipe.kind == "bridge" and pipe.pipe.lower() != hx_link.PIPE.lower()


def test_without_the_guard_that_pipe_would_be_chosen(real_pipe_there, monkeypatch):
    """(The test above means something: unguarded, with no pipe setting, the real pipe there is the one taken.)"""
    monkeypatch.delenv("HXU_LINK_PIPE")
    assert hx_link.choose(exists=lambda name: name.lower() == hx_link.PIPE.lower()).pipe == hx_link.PIPE


def test_the_real_pipe_and_usb_are_refused():
    with pytest.raises(conftest.RealLinkTried):
        hx_link.connect_pipe(hx_link.PIPE)
    with pytest.raises(conftest.RealLinkTried):
        hx_link.connect_pipe(hx_link.PIPE.upper())
    with pytest.raises(conftest.RealLinkTried):
        hx_ctl.HxCtl(link="usb")


def test_a_tool_started_by_a_test_inherits_the_pinned_link():
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import hx_link, os; c = hx_link.choose(dict(os.environ, "
            "HX_LINK='pipe')); print(c.pipe)")
    out = subprocess.run([sys.executable, "-c", code, str(AUTO / "hx")], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().lower() != hx_link.PIPE.lower() and "hxu-test-none-" in out.stdout
