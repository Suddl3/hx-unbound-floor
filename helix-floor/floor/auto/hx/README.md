# hx/: HX Edit's USB protocol

`hx_ctl.py` and `hx_dfu_reboot.py` are by Derek Bui ([nocaseguy](https://github.com/nocaseguy)). They were copied from [hx-stomp-nam-lite](https://github.com/nocaseguy/hx-stomp-nam-lite) `tools/` at `aa5f5a81f635` (GPL-3.0-or-later, as this repository). `hx_dfu_reboot.py` is unchanged. `hx_ctl.py` has one addition here: the link choice below (`HxCtl`'s `link`, `Channel`'s bridge mode). `hx_link.py` is this repository's.

The Floor tools in `auto/` (`floor_peek`, `floor_poke`, `floor_mirror` and those built on them) talk to the Floor through them.

They need these packages:

```
pip install pyusb msgpack libusb-package
```

`libusb-package` supplies libusb on Windows, and `auto/usb_backend.py` loads it. Close HX Edit before using any of these tools: only one program can hold the Floor's USB link.

## The link: direct USB, or through HX Edit (`hx_link.py`)

HX Edit Unbound's link bridge (hx-edit-unbound `docs/LINK_SHARING.md`) lets these tools reach the Floor while HX Edit runs: a proxy `WinUSB.dll` in HX Edit's own copy makes the pipe `\\.\pipe\hx-unbound-floor-link`, and a Floor firmware built with `NAM_BRIDGE_PORT=1` (`helix-floor/docs/BRIDGE_PORT.md`) serves the editor service a second time on port `0x03F1`.

| Setting | |
|---|---|
| `HX_LINK=usb` | direct USB only, as before (HX Edit closed) |
| `HX_LINK=pipe` | the bridge only; no pipe is an error, never USB |
| `HX_LINK` unset or `auto` | the bridge when its pipe exists, else USB |
| `HXU_LINK_PIPE` | the pipe's name (tests) |
| `HX_LINK_HOST` | the bridge's host address, `0x10F0` (default) to `0x10F3` |
| `HX_LINK_NUDGE` | the bridge's stalled-reply nudge, in seconds: `0.25` (default); `0` turns it off |

Through the bridge, `HxCtl` opens only the editor stream, from the host address to port `0x03F1`: no notify stream (HX Edit services its own) and no librarian. It sends only reads and the HX Unbound poke (`0x16`, `0x17`, `0x4f`, `0x50`, `0x52`; `hx_ctl.BRIDGE_COMMANDS`). Its errors, all `hx_dfu_reboot.ProtocolError`s with a `why`:

- `NoBridgePort` (`no-bridge-port`): the SYN to `0x03F1` was not answered within 1.5 s. A FIN closes the half-open stream. The Floor's firmware has no bridge port.
- `BridgeBusy` (`bridge-busy`): another program has the pipe (it takes one client).
- `BridgeGone` (`bridge-gone`): the pipe closed during the run (HX Edit closed), or `HX_LINK=pipe` and there is no pipe.

**A reply that stalls part way** (session A's step 5, 2026-12-07: the Floor sent 16 of a reply's 17 bytes, in the same millisecond as a reply to HX Edit, and the 17th never came). Through the bridge, `hx_ctl.Channel` waits `HX_LINK_NUDGE` seconds with no new byte in the middle of a message, then takes what it has and sends one window update, as HX Edit does after every read. `hx_ctl.NUDGES` records each one, and whether the rest then came. A timeout now says how many bytes it had and shows them. `bridge_stress.py` (in `auto/`) sends that same small `0x50` request flat out while HX Edit is used, to catch it; `--no-nudge` lets a stall stop the run, with the proxy's `HXU_PROXY_LOG_FRAMES=2` logging the frames' bytes.

**A reply for another request** (`hx_ctl.MixedReply`). Through the bridge, a reply must carry the number of the request just sent. The bridge-port firmware can build a reply while it answers HX Edit and mix the two: the stress run on 2026-12-07 got our reply wrapped in one for HX Edit's request, 1 in 5,881. Such a reply is refused with its bytes, never used. Until the firmware is fixed, don't write to the Floor through the bridge: a look reads the eMMC before it writes it.

**Pacing** (`floor_poke.Poke`, `hx_link.Pacer`): after each write request, a pause of `took * (1 - duty) / duty`, during which the link keeps being read and heartbeats go on. The duty is `Poke(pace=...)` (`floor_look.py --pace`), else `HX_LINK_PACE`, else 0.5 through the bridge and 1 (no pause) on USB. Reads are not paced.
