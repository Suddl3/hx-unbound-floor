import json
import os
import sys
import uuid
from pathlib import Path

import pytest

import nam_lite

# No test reaches a real link, whatever runs on this PC: HX Edit's link bridge (its pipe exists while HX Edit runs with
# it, and HX_LINK unset would take it) or the Floor's own USB. The link settings are pinned before any test module is
# imported, so the subprocesses tests start inherit them too; the two link modules are loaded here, so every test
# imports the very modules guarded below.
HX = Path(__file__).resolve().parents[1] / "helix-floor" / "floor" / "auto" / "hx"
if str(HX) not in sys.path:
    sys.path.append(str(HX))
import hx_dfu_reboot  # noqa: E402
import hx_link  # noqa: E402

LINK_SETTINGS = ("HX_LINK", "HX_LINK_HOST", "HX_LINK_PACE")


def none_pipe():
    return r"\\.\pipe\hxu-test-none-" + uuid.uuid4().hex


os.environ["HXU_LINK_PIPE"] = none_pipe()
for _name in LINK_SETTINGS:
    os.environ.pop(_name, None)


class RealLinkTried(AssertionError):
    """A test went for a real link: the real bridge pipe, or real USB without a stand-in."""


def is_real_pipe(name):
    return str(name).lower() == hx_link.PIPE.lower()


def _refuse_usb(*a, **kw):
    raise RealLinkTried("a test tried the Floor's real USB link: give it a stand-in (hx_dfu_reboot.UsbLink)")


def guard_links(mp):
    """The real bridge pipe never exists for a test, and connecting to it fails; UsbLink refuses until a test puts its
    own stand-in in its place."""
    exists, connect = hx_link.pipe_exists, hx_link.connect_pipe

    def pipe_exists(name):
        return False if is_real_pipe(name) else exists(name)

    def connect_pipe(name):
        if is_real_pipe(name):
            raise RealLinkTried("a test tried HX Edit's real link bridge pipe " + hx_link.PIPE)
        return connect(name)
    mp.setattr(hx_link, "pipe_exists", pipe_exists)
    mp.setattr(hx_link, "connect_pipe", connect_pipe)
    mp.setattr(hx_dfu_reboot, "UsbLink", _refuse_usb)


@pytest.fixture(autouse=True)
def no_real_link_bridge(monkeypatch):
    """Every test: a pipe name nobody made, today's link settings cleared, and the guards above. A test that wants a
    bridge sets them itself (its own simulated pipe); one that wants USB puts in its own UsbLink stand-in."""
    monkeypatch.setenv("HXU_LINK_PIPE", none_pipe())
    for name in LINK_SETTINGS:
        monkeypatch.delenv(name, raising=False)
    guard_links(monkeypatch)


def nam_json(weights, slimmable=False, metadata=None, **layer):
    """A .nam file's text: a 3-channel A2 Lite WaveNet (made up, no capture in the repo)."""
    lc = {"channels": nam_lite.C, "kernel_sizes": list(nam_lite.nam_pack.KERNEL),
          "dilations": list(nam_lite.nam_pack.DILATION),
          "activation": [{"type": "LeakyReLU", "negative_slope": 0.01}] * 23, "gating_mode": ["none"] * 23}
    lc.update(layer)
    m = {"architecture": "WaveNet", "config": {"layers": [lc]}, "weights": list(weights), "sample_rate": 48000}
    if slimmable:
        big = {"architecture": "WaveNet", "config": {"layers": [dict(lc, channels=8)]}, "weights": [0.0]}
        m = {"architecture": "SlimmableContainer", "config": {"submodels": [{"model": big}, {"model": m}]}}
    if metadata is not None:
        m["metadata"] = metadata
    return json.dumps(m)


@pytest.fixture(scope="session")
def weights():
    return nam_lite.placeholder()


@pytest.fixture
def nam_file(tmp_path, weights):
    """make(weights=None, name="m.nam", **options) -> path of a .nam written from nam_json()."""
    def make(w=None, name="m.nam", **kw):
        p = tmp_path / name
        p.write_text(nam_json(weights if w is None else w, **kw))
        return p
    return make
