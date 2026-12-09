"""Where things are in the firmware on the Floor, found from the Floor itself: no developer file (.live.json) needed.

The live tools need a few addresses of the build on the unit: the poke's pointer (`fm_ptr`, for the bulk write every
Send to Floor and look change uses) and, for developer tools only, the screen mirror's and DSP meter's bases and two
meter words (`mirror`, `meter`, `dm_imgs`, `dm_cfg`). They differ from one build mix to another. They are found here,
in this order, and the first that answers wins:

  1. the identify query (editor command 0x4f, unbound_info.py): builds from "ver" 2 list them under the key "la"
     ([mirror, fm_ptr, meter, dm_imgs, dm_cfg], nil for a module the build does not have). One request.
  2. the probe (m4/addr_probe.s), for every older build with the screen mirror's poke: a small piece of code is
     uploaded to free SDRAM and called by the poke; while it runs, the poke's pointer word holds the code's own address,
     so the one word equal to it in the RAM around the call's return address is fm_ptr. One peek window (about 2 s);
     nothing is installed and nothing outside RAM is read. It also finds the mirror's base when the module is this
     checkout's version. It does not find the meter's words (only developer tools use them).
  3. the developer file, HX_LIVE_JSON or auto/live.json (build_floor2.py writes <out.hxf>.live.json): for developer
     tools, and only where 1 and 2 did not answer. When the probe found fm_ptr, the file is used for the other words
     only if its fm_ptr is the same (a file of another build is set aside, not trusted).

No user is ever asked for the file: a Floor whose firmware has no poke cannot take pictures from the PC at all, and
the tools say so in plain words.

  floor_addresses.py          prints what was found and where from (HX Edit closed). Read only, apart from the probe's
                              88 bytes and its copy in free SDRAM (gone at the next restart).
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import floor_poke  # noqa: E402

KEYS = ("mirror", "fm_ptr", "meter", "dm_imgs", "dm_cfg")      # the identify answer's "la", in this order
NEEDED = ("fm_ptr",)            # what Send to Floor and look changes need; the rest is for developer tools

# m4/addr_probe.s assembled (test_addr_probe.py checks it against the source and runs it in the emulator)
PROBE_BIN = bytes.fromhex(
    "10b5714621f00301104b994202d24ff0805401e00e4c0f4ba1f50060a04228bf044601f50060984238bf0346064a70461060546093600c"
    "329c4204d254f8040b42f8040bf8e710bd00000000000002100000081000200910")
PROBE_OUT = 72                  # out_at: where the copy goes
PROBE_AT = 0x29F02400           # free SDRAM (docs/firmware_map.json "addr-probe-stub"), beside the other call stubs
PROBE_COPY = 0x29F0A000         # free SDRAM (docs/firmware_map.json "addr-probe-copy"): 12 bytes, then up to 4096
COPY_MAX = 12 + 2 * 2048


class NotFound(Exception):
    """No address source answered; .why is a short reason."""

    def __init__(self, message, why="no-addresses"):
        super().__init__(message)
        self.why = why


def from_identify(reply):
    """{key: int or None} from an identify answer's "la", or None when the answer has no such key (ver 1 builds)."""
    la = reply.get("la") if isinstance(reply, dict) else None
    if not isinstance(la, (list, tuple)) or len(la) < len(KEYS):
        return None
    out = {}
    for key, value in zip(KEYS, la):
        if value is None or value == 0:
            out[key] = None
        elif isinstance(value, int) and in_ram(value):
            out[key] = value
        else:
            return None                         # (not an address in RAM: not trusted at all)
    return out


def in_ram(value):
    return any(lo <= value < hi for lo, hi in floor_poke.RAM)


def probe_code(copy_at=PROBE_COPY):
    code = bytearray(PROBE_BIN)
    struct.pack_into("<I", code, PROBE_OUT, copy_at)
    return bytes(code)


def read_probe(raw, stub_at=PROBE_AT, mirror_bin=None):
    """What the probe's copy says: {"fm_ptr", "mirror" (None when this checkout's mirror module is not found there),
    "lr"}. Raises NotFound when the copy does not say it for sure (no word, or more than one, equal to the probe's
    address)."""
    lr, lo, hi = struct.unpack_from("<3I", raw)
    if not (in_ram(lr) and lo < hi and hi - lo <= COPY_MAX - 12 and lo % 4 == 0 and in_ram(lo) and in_ram(hi - 1)):
        raise NotFound(f"the probe did not run as expected (lr {lr:#x}, copy {lo:#x}..{hi:#x})", why="probe")
    words = raw[12:12 + hi - lo]
    want = struct.pack("<I", stub_at)
    hits = [lo + k for k in range(0, len(words) - 3, 4) if words[k:k + 4] == want]
    if len(hits) != 1:
        raise NotFound(f"the probe found {len(hits)} places for the poke's pointer near {lr:#x}", why="probe")
    fm_ptr = hits[0]
    mirror = None
    if mirror_bin is None:
        mirror_bin = _mirror_module()
    if mirror_bin:
        code, syms = mirror_bin
        head = code[:syms["fm_seq"]]            # (the words from fm_seq on change at run time)
        at = words.find(head)
        if at >= 0 and at % 4 == 0 and lo + at + syms["fm_ptr"] == fm_ptr:
            mirror = lo + at
    return {"fm_ptr": fm_ptr, "mirror": mirror, "lr": lr}


def _mirror_module():
    try:
        import screen_mirror
        return screen_mirror.load()
    except Exception:                           # noqa: BLE001  (the module files are not there: the mirror stays unknown)
        return None


def probe(p):
    """Run the probe on the Floor (p: floor_poke.Poke) and read its answer back: read_probe's dict."""
    import floor_peek
    p.write(PROBE_COPY, bytes(12))              # (a probe that did not run leaves no old answer to read)
    p.write(PROBE_AT, probe_code())
    p.call(PROBE_AT)
    pk = floor_peek.Peek(p.ctl)
    try:
        raw = pk.read(PROBE_COPY, COPY_MAX)
    finally:
        pk.close()
    return read_probe(raw)


def from_file(path=None):
    """The developer file's addresses (floor_poke.live), or None when there is none."""
    path = path or floor_poke.LIVE
    if not os.path.isfile(path):
        return None
    try:
        return floor_poke.live(path)
    except (OSError, ValueError, AssertionError):
        return None


def resolve(p, reply=False, file_path=None):
    """The addresses of the build on the unit: {key: int or None for each of KEYS, "source": "identify" | "probe" |
    "file"}. reply: the identify answer when the caller has asked already (None: the firmware has no 0x4f; False: ask
    here). Raises NotFound when nothing gives fm_ptr."""
    if reply is False:
        try:
            import floor_info
            reply = floor_info.identify(p.ctl)
        except Exception:                       # noqa: BLE001  (no answer in time: as a firmware without 0x4f)
            reply = None
    said = from_identify(reply)
    if said and said.get("fm_ptr"):
        return dict(said, source="identify")
    fileaddrs = from_file(file_path)
    try:
        found = probe(p)
    except NotFound as e:
        problem = e
        found = None
    except (Exception, SystemExit) as e:        # noqa: BLE001  (a build without the poke refuses it)
        problem = NotFound(f"the Floor did not take the probe ({e})", why="no-poke")
        found = None
    if found:
        out = {key: None for key in KEYS}
        out.update(fm_ptr=found["fm_ptr"], mirror=found["mirror"], source="probe")
        if fileaddrs and fileaddrs.get("fm_ptr") == found["fm_ptr"]:
            for key in KEYS:
                if out.get(key) is None and isinstance(fileaddrs.get(key), int):
                    out[key] = fileaddrs[key]
        return out
    if fileaddrs and fileaddrs.get("fm_ptr"):
        out = {key: fileaddrs.get(key) for key in KEYS}
        return dict(out, source="file")
    raise problem


def words(found):
    return {k: (f"{v:#x}" if isinstance(v, int) else v) for k, v in found.items()}


def main():
    with floor_poke.Poke() as p:
        try:
            found = resolve(p)
        except NotFound as e:
            print(f"not found: {e}")
            return 1
    print(json.dumps(words(found)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
