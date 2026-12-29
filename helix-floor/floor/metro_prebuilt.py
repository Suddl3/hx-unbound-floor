#!/usr/bin/env python3
"""The metronome's code, compiled ahead of time (m4/metronome.json lists it) so that a build needs no compiler: the
browser builder has none.

  python metro_prebuilt.py --prebuild     compile every part again into m4/ (needs zig: pip install ziglang==0.17.1)
  python metro_prebuilt.py --check        compile every part again and compare it with m4/ (writes nothing)

Another zig makes other bytes from the same source: m4/metronome.json records the version the files were made with, and
--check needs that one.

Two kinds of parts: the audio core's click engine (m4/m0_click.s at m0_click.GAP) and the M4 module (metronome._compile).
The module is linked at its address and carries the event post's target it chains behind, so there is one file per pair
the builder's mixes have (PLACES). Both hold our code alone: where the image's own bytes go the files have
metronome.py's stand-ins, which metronome.build replaces with the bytes of the image being built.

METRO_COMPILE=1 compiles what a build or a test asks for instead (any address). A store mix's debug twin has its modules
at places of its own: it compiles the metronome's.

m4/metronome.json records the MD5 of every compile's inputs (the source and the whole command line: the settings'
fields, the addresses, the module's other parts), found again without a compiler by `inputs`: the tests say when a file
is stale."""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

M4 = os.path.join(HERE, "m4")
MANIFEST = os.path.join(HERE, "m4", "metronome.json")
LOOK = None                                                 # (with Look A: its own run-time target, metronome._compile)
# (the module's address, the post target): without a store, with the store (C), with NAM Full (F); with Look A, with the
# DSP meter but no Look A (its trampoline's target without and with NAM Pedal / Lite; NAM Full has those blocks), and
# without the meter (the replay in the module's own tail, stage_metro.thunk). The store's and NAM Full's places are on a
# 4 KB boundary (fn_hole.ALIGN): a part before the module that grows stays below it, up to the boundary
PLACES = tuple((at, target) for at, targets in (
    (0x100119A4, (LOOK, 0x1001FD7F, 0x1001F9D7, 0x10014BD1)),
    (0x10016000, (LOOK, 0x1001FD7F, 0x1001F9D7, 0x1001922D)),
    (0x10018000, (LOOK, 0x1001F9D7, 0x1001B22D))) for target in targets)
_MAN = {}


def compiling():
    return os.environ.get("METRO_COMPILE") == "1"


def key(at, target):
    return f"{at:#x} {'look' if target is LOOK else format(target, '#x')}"


def md5(data):
    return hashlib.md5(data).hexdigest()


def manifest():
    if not _MAN:
        _MAN.update(json.load(open(MANIFEST)))
    return _MAN


def _load(e):
    with open(os.path.join(M4, e["file"]), "rb") as f:
        data = f.read()
    assert md5(data) == e["md5"], f"m4/{e['file']} is not the one m4/metronome.json lists"
    return data


def engine():
    """The click engine's code at m0_click.GAP's start."""
    return _load(manifest()["engine"])


def size():
    """The M4 module's length (the same in every place)."""
    return manifest()["size"]


def module(at, target=LOOK):
    """metronome._compile(at, target), prebuilt -> (bytes with the stand-ins, symbols)."""
    e = manifest()["modules"].get(key(at, target))
    if not e and os.environ.get("NAM_STORE_DEBUG") == "1":      # (a debug twin: never a page build)
        import metronome
        return metronome._compile(at, target)
    if not e:
        raise SystemExit(f"no prebuilt metronome module for this build ({key(at, target)}): for a page mix, add the place "
                         "to metro_prebuilt.PLACES and run metro_prebuilt.py --prebuild; for another build, set "
                         "METRO_COMPILE=1 (needs zig: pip install ziglang)")
    code = _load(e)
    assert len(code) == size(), f"m4/{e['file']}: {len(code)} B, not {size()}"
    return code, {k: int(v, 16) for k, v in e["symbols"].items()}


# ---- making and checking the files (none of this runs in a build)

def zig_version():
    """The installed zig's version."""
    import subprocess
    return subprocess.run([sys.executable, "-m", "ziglang", "version"], check=True, capture_output=True, text=True,
                          timeout=60).stdout.strip()


def _recorder(calls, compile_):
    """look_boot.compile_ with each call's inputs noted: the source (git's line endings), the flags, the address, the
    symbols asked for and the linker script."""
    def run(src, flags, at, names=(), ld=None):
        import look_boot as lb
        ld = lb.LD if ld is None else ld
        with open(src, "rb") as f:
            source = md5(f.read().replace(b"\r\n", b"\n"))
        calls.append([os.path.basename(src), source, list(flags), at, list(names), md5(ld.encode())])
        return compile_(src, flags, at, names, ld)
    return run


def _with_compile(compile_, work):
    """work() with look_boot.compile_ replaced and METRO_COMPILE=1 -> (its result, the MD5 of the calls' inputs)."""
    import look_boot as lb
    import metronome
    calls, real, env = [], lb.compile_, os.environ.get("METRO_COMPILE")
    metronome._CACHE.clear()
    lb.compile_, os.environ["METRO_COMPILE"] = _recorder(calls, compile_ or real), "1"
    try:
        return work(), md5(json.dumps(calls).encode())
    finally:
        lb.compile_ = real
        metronome._CACHE.clear()
        if env is None:
            del os.environ["METRO_COMPILE"]
        else:
            os.environ["METRO_COMPILE"] = env


def _engine_work():
    import m0_click
    return m0_click.build_image()[0]


def _module_work(at, target):
    import metronome
    metronome._CACHE["engine"] = _known_engine()            # (its own entry; the module takes its two addresses)
    return metronome._compile(at, target)


def _known_engine():
    import m0_click
    return None, m0_click.image_block(), dict(click_tx=m0_click.GAP[0], ctl=m0_click.FREE[0])


def inputs(at=None, target=LOOK):
    """The MD5 of the inputs that compiling a part now would have, with no compiler run: each compile is answered from
    the committed file. at None: the click engine."""
    if at is None:
        code = engine()
        return _with_compile(lambda src, flags, a, names, ld: (code, {n: a for n in names}), _engine_work)[1]
    import metronome
    code, syms = module(at, target)
    ends = [syms["mm_filter"], syms["mp_commands"], syms["mc_init"], syms["mc_init"] + metronome.CORE_ROOM]    # its parts' (metro_tick first)

    def answer(src, flags, a, names, ld):
        return code[a - at:min(e for e in ends if e > a) - at], {n: syms[n] for n in names}
    return _with_compile(answer, lambda: _module_work(at, target))[1]


def compiled(place):
    """A part compiled now: place None (the engine) or (at, target) -> (bytes, symbols, its inputs' MD5)."""
    if place is None:
        code, h = _with_compile(None, _engine_work)
        return code, {}, h
    (code, syms), h = _with_compile(None, lambda: _module_work(*place))
    return code, syms, h


def file_of(place):
    if place is None:
        return "m0_click.bin"
    at, target = place
    return f"metronome_{at:08x}_{'look' if target is LOOK else format(target, '08x')}.bin"


def compile_all(n=12):
    """{place: compiled(place)}, each in a process of its own, n at once."""
    from concurrent.futures import ProcessPoolExecutor
    places = (None,) + PLACES
    with ProcessPoolExecutor(n) as pool:
        return dict(zip(places, pool.map(compiled, places)))


def prebuild():
    parts = compile_all()
    man = {"zig": zig_version(), "size": len(parts[PLACES[0]][0]), "engine": None, "modules": {}}
    for place, (code, syms, h) in parts.items():
        with open(os.path.join(M4, file_of(place)), "wb") as f:
            f.write(code)
        e = {"file": file_of(place), "md5": md5(code), "inputs": h}
        if place is None:
            man["engine"] = e
        else:
            assert len(code) == man["size"], (place, len(code), man["size"])
            man["modules"][key(*place)] = dict(e, symbols={k: hex(v) for k, v in sorted(syms.items())})
    with open(MANIFEST, "w", newline="\n") as f:
        f.write(json.dumps(man, indent=1) + "\n")
    print(f"wrote {MANIFEST}: the click engine and {len(PLACES)} modules of {man['size']} B")


def check():
    """Every part compiled again == the committed file; returns the names that differ."""
    man, bad, zig = manifest(), [], zig_version()
    if zig != man["zig"]:
        raise SystemExit(f"m4/metronome.json's parts were made with zig {man['zig']}, this is {zig}: the same source gives "
                         f"other bytes. For --check: pip install ziglang=={man['zig']}")
    for place, (code, syms, h) in compile_all().items():
        e = man["engine"] if place is None else man["modules"][key(*place)]
        if code != _load(e) or h != e["inputs"] or (place and syms != module(*place)[1]):
            bad.append(e["file"])
    return bad


if __name__ == "__main__":
    if sys.argv[1:] == ["--prebuild"]:
        prebuild()
    elif sys.argv[1:] == ["--check"]:
        stale = check()
        sys.exit(f"differs from a fresh compile: {', '.join(stale)}" if stale else print("every part is a fresh compile's"))
    else:
        sys.exit("usage: metro_prebuilt.py --prebuild | --check")
