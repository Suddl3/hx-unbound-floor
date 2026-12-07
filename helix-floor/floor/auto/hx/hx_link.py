"""hx_link.py - which link the Floor tools use: today's direct USB, or HX Edit Unbound's link bridge.

The link bridge (hx-edit-unbound docs/LINK_SHARING.md): a proxy WinUSB.dll in HX Edit's own copy passes HX Edit's
traffic through and makes a named pipe, \\\\.\\pipe\\hx-unbound-floor-link. One client at a time sends and receives one
transport frame per message on host addresses 0x10F0..0x10F3; the proxy puts the client's frames on the Floor's USB
link and hands back the frames addressed to that range. A Floor built with NAM_BRIDGE_PORT=1 (BRIDGE_PORT.md) serves the
editor service a second time on port 0x03F1, so the bridge opens its own stream there while HX Edit holds 0x03ED.

The choice (HxCtl and everything on it: floor_poke, floor_peek, floor_look.py):
  HX_LINK=usb      direct USB only (HX Edit must be closed), as before the bridge
  HX_LINK=pipe     the bridge only: no pipe is an error (BridgeGone), never USB
  unset or auto    the bridge when its pipe exists (checked without connecting to it), else USB
  HXU_LINK_PIPE    the pipe's name (tests; a file system path there is an AF_UNIX socket, for the tests on Linux)
  HX_LINK_HOST     the bridge's host address, 0x10F0 (default) .. 0x10F3
"""

import os
import time
from collections import namedtuple

import hx_dfu_reboot as hxu

PIPE = r'\\.\pipe\hx-unbound-floor-link'
PIPE_PREFIX = '\\\\.\\pipe\\'
BRIDGE_HOSTS = range(0x10F0, 0x10F4)        # the host addresses the proxy routes to the pipe (winusb_proxy.c)
BRIDGE_HOST = 0x10F0
BRIDGE_PORT = 0x03F1                        # the bridge port of a Floor built with NAM_BRIDGE_PORT=1
BRIDGE_SVC = 6                              # the editor service, the only one the bridge port serves
SYN_WAIT = 1.5                              # a SYN to 0x03F1 unanswered this long: the firmware has no bridge port
CONNECT_WAIT = 2.0                          # the pipe taken by another client this long: BridgeBusy

ERROR_FILE_NOT_FOUND, ERROR_SEM_TIMEOUT, ERROR_PIPE_BUSY = 2, 121, 231

Choice = namedtuple('Choice', 'kind pipe host')     # kind 'usb' | 'bridge'


class BridgeError(hxu.ProtocolError):
    """The link bridge failed. why: the floor_look.py error code the editor reads."""
    why = 'bridge-gone'


class NoBridgePort(BridgeError):
    why = 'no-bridge-port'


class BridgeBusy(BridgeError):
    why = 'bridge-busy'


class BridgeGone(BridgeError):
    why = 'bridge-gone'


class LinkSettingError(ValueError):
    """HX_LINK or HX_LINK_HOST holds something else."""


NO_BRIDGE_PORT = ("This Floor's firmware has no bridge port (0x03F1 did not answer through HX Edit's link): close HX "
                  "Edit to change the Floor, or put a firmware built with the link bridge on it.")
BUSY = "Another program is using HX Edit's link bridge to the Floor: wait until it is done, or close HX Edit."
GONE = "The link through HX Edit closed (HX Edit was closed, or lost the Floor): try again; with HX Edit closed it goes by USB."
NO_PIPE = "No link through HX Edit (HX Edit is not running with the link bridge, or has not found the Floor yet)."


def pipe_exists(name):
    """Whether the bridge's pipe exists, without connecting to it (the proxy's pipe takes one client). A name that is
    not a Windows pipe is an AF_UNIX socket's path (the tests on Linux)."""
    if not name.lower().startswith(PIPE_PREFIX):
        return os.path.exists(name)
    if os.name != 'nt':
        return False
    try:
        return name[len(PIPE_PREFIX):].lower() in {n.lower() for n in os.listdir(PIPE_PREFIX)}
    except OSError:
        return False


def choose(env=None, exists=None):
    """The link the environment asks for: Choice('usb' | 'bridge', pipe name, host address)."""
    env = os.environ if env is None else env
    exists = exists or pipe_exists
    mode = (env.get('HX_LINK') or 'auto').strip().lower()
    if mode not in ('usb', 'pipe', 'auto'):
        raise LinkSettingError('HX_LINK is %r: it takes usb, pipe or auto' % env.get('HX_LINK'))
    name = env.get('HXU_LINK_PIPE') or PIPE
    raw = (env.get('HX_LINK_HOST') or '').strip()
    try:
        host = int(raw, 0) if raw else BRIDGE_HOST
    except ValueError:
        host = None
    if host not in BRIDGE_HOSTS:
        raise LinkSettingError('HX_LINK_HOST is %r: it takes 0x10F0 .. 0x10F3 (the proxy sends nothing else to the pipe)'
                               % raw)
    if mode == 'usb':
        return Choice('usb', None, None)
    if mode == 'pipe' or exists(name):
        return Choice('bridge', name, host)
    return Choice('usb', None, None)


def _win_connect(name, wait=CONNECT_WAIT):
    """multiprocessing.connection.PipeClient with a short wait (its own waits 20 s for a busy pipe)."""
    import _winapi
    from multiprocessing.connection import PipeConnection
    end = time.monotonic() + wait
    while True:
        try:
            _winapi.WaitNamedPipe(name, 250)
            handle = _winapi.CreateFile(name, _winapi.GENERIC_READ | _winapi.GENERIC_WRITE, 0, _winapi.NULL,
                                        _winapi.OPEN_EXISTING, _winapi.FILE_FLAG_OVERLAPPED, _winapi.NULL)
        except OSError as error:
            if getattr(error, 'winerror', None) in (ERROR_SEM_TIMEOUT, ERROR_PIPE_BUSY) and time.monotonic() < end:
                continue
            raise
        break
    _winapi.SetNamedPipeHandleState(handle, _winapi.PIPE_READMODE_MESSAGE, None, None)
    return PipeConnection(handle)


def connect_pipe(name):
    """A multiprocessing Connection to the pipe (one message a frame); OSError when there is none or it is taken."""
    if name.lower().startswith(PIPE_PREFIX):
        if os.name != 'nt':
            raise FileNotFoundError(ERROR_FILE_NOT_FOUND, 'no Windows pipes here', name)
        return _win_connect(name)
    from multiprocessing.connection import Client
    return Client(name, family='AF_UNIX')


def _busy(error):
    return getattr(error, 'winerror', None) in (ERROR_SEM_TIMEOUT, ERROR_PIPE_BUSY) or getattr(error, 'busy', False)


class PipeLink:
    """The bridge's pipe with hx_dfu_reboot.UsbLink's write / read / purge / close: one transport frame per message each
    way. connect(name) -> a Connection (send_bytes, recv_bytes, poll, close): connect_pipe, or a test's."""

    mtu = 512                           # the Floor's bulk packet size, as UsbLink reads it (the SYN carries it)
    kind = 'bridge'

    def __init__(self, name=PIPE, verbose=False, connect=None):
        self.name, self.verbose = name, verbose
        try:
            self.conn = (connect or connect_pipe)(name)
        except OSError as error:
            if _busy(error):
                raise BridgeBusy(BUSY) from None
            raise BridgeGone('%s (%s: %s)' % (NO_PIPE, name, error)) from None
        self.closed = False
        if verbose:
            print('pipe %s: connected' % name)

    def _gone(self, error):
        self.closed = True
        return BridgeGone('%s (%s)' % (GONE, error or 'the pipe ended'))

    def write(self, data, what):
        if self.verbose:
            print('OUT pipe    %3d bytes  %-26s %s' % (len(data), what, hxu.hexs(data)))
        if self.closed:
            raise self._gone('closed')
        try:
            self.conn.send_bytes(data)
        except (OSError, EOFError) as error:
            raise self._gone(error) from None

    def read(self, timeout_ms=100):
        if self.closed:
            raise self._gone('closed')
        try:
            if not self.conn.poll(timeout_ms / 1000):
                return b''
            b = self.conn.recv_bytes()
        except (OSError, EOFError) as error:
            raise self._gone(error) from None
        if self.verbose:
            print('IN  pipe    %3d bytes  %-26s %s' % (len(b), '', hxu.hexs(b)))
        return b

    def purge(self, seconds=1.0):
        end = time.monotonic() + seconds
        n = 0
        while time.monotonic() < end:
            n += len(self.read(50))
        if n and self.verbose:
            print('purged %d stale bytes from the pipe' % n)

    def close(self):
        self.closed = True
        try:
            self.conn.close()
        except OSError:
            pass


# ---- pacing: the bridge's writes leave HX Edit room on the Floor's one command queue ----------------------------------

PACE_BRIDGE, PACE_USB = 0.5, 1.0            # default duty: half on the bridge, none on USB


def pace_duty(kind, given=None, env=None):
    """The duty (0 < duty <= 1) for a run on link `kind`: `given` (a tool's --pace), else HX_LINK_PACE, else 0.5 on the
    bridge and 1.0 (no pause) on USB."""
    env = os.environ if env is None else env
    raw = given if given is not None else env.get('HX_LINK_PACE')
    if raw is None or str(raw).strip() == '':
        return PACE_BRIDGE if kind == 'bridge' else PACE_USB
    try:
        duty = float(raw)
    except ValueError:
        duty = None
    if duty is None or not 0 < duty <= 1:
        raise LinkSettingError('the pace is %r: it takes a duty above 0 and at most 1 (0.5: a pause as long as each '
                               'write; 1: no pause)' % (raw,))
    return duty


class Pacer:
    """After each write request, a pause of took * (1 - duty) / duty, so the writes hold the Floor's command queue for
    `duty` of the time. sleep(seconds): the pause (a link's idle, which keeps reading and sending heartbeats); clock:
    time.monotonic (tests give their own). paused: the seconds paused; gaps: each pause."""

    def __init__(self, duty=1.0, sleep=time.sleep, clock=time.monotonic):
        assert 0 < duty <= 1, duty
        self.duty, self.sleep, self.clock = duty, sleep, clock
        self.count, self.paused, self.gaps = 0, 0.0, []

    def request(self, send, *args, **kw):
        """send(*args, **kw), a write request; then the pause."""
        if self.duty >= 1:
            return send(*args, **kw)
        t0 = self.clock()
        out = send(*args, **kw)
        self.after(self.clock() - t0)
        return out

    def after(self, took):
        if self.duty >= 1:
            return 0.0
        gap = max(0.0, took) * (1 - self.duty) / self.duty
        self.count += 1
        self.paused += gap
        self.gaps.append((took, gap))
        if gap > 0:
            self.sleep(gap)
        return gap
