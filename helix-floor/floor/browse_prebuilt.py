#!/usr/bin/env python3
"""Browsing settings' code, compiled ahead of time (m4/browse.json lists it) so that a build needs no compiler: the browser
builder has none.

  python browse_prebuilt.py --prebuild    compile every part again into m4/ (needs zig: pip install ziglang)
  python browse_prebuilt.py --check       compile every part again and compare it with m4/ (writes nothing)

Two compiles: the module (browse.build: one address, so one file for every mix) and Look A's screen module with the
waiting card (look_panel.browsing: its two parts, beside the pair without it that m4/look_a.json lists). The second takes the
drawings and the font from m4/look_panel_far.bin: after stage_look.py --prebuild, run this one's too.

BROWSE_COMPILE=1 compiles what a build or a test asks for instead. Anything but the module every build has (BROWSE_PARTS
and BROWSE_PHASE, a test's own address, defines or symbols) is always compiled.

m4/browse.json records the MD5 of each source a compile reads and of the rest of its command (the settings' fields, the
addresses, the symbols, the linker script); `stale` finds them again without a compiler."""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

M4 = os.path.join(HERE, "m4")
MANIFEST = os.path.join(HERE, "m4", "browse.json")
FILES = {"module": "browse.bin", "panel": "look_panel_browse.bin", "far": "look_panel_far_browse.bin"}
LOOKS = ("panel", "far")                        # the screen module's two parts, as m4/look_a.json names them
_MAN = {}


def compiling():
    return os.environ.get("BROWSE_COMPILE") == "1"


def md5(data):
    return hashlib.md5(data).hexdigest()


def manifest():
    if not _MAN:
        with open(MANIFEST, encoding="utf-8") as f:
            _MAN.update(json.load(f))
    return _MAN


def _load(name):
    e = manifest()["parts"][name]
    with open(os.path.join(M4, e["file"]), "rb") as f:
        data = f.read()
    assert md5(data) == e["md5"], f"m4/{e['file']} is not the one m4/browse.json lists"
    return data


def module():
    """browse.build()'s module at browse.BASE, prebuilt -> (its bytes, its symbols)."""
    return _load("module"), {k: int(v, 16) for k, v in manifest()["symbols"].items()}


def looks():
    """Look A's screen module with the waiting card -> {part: (its address, its bytes)}."""
    if compiling() or os.environ.get("LOOK_COMPILE") == "1":
        import look_panel as lp
        return dict(zip(LOOKS, zip((lp.VA, lp.FAR_VA), lp.browsing())))
    return {name: (int(manifest()["parts"][name]["at"], 16), _load(name)) for name in LOOKS}


# ---- making and checking the files (none of this runs in a build)

def _source(path):
    with open(path, "rb") as f:
        data = f.read()
    return md5(data if path.endswith(".bin") else data.replace(b"\r\n", b"\n"))


def includes(name):
    """m4/<name> and every file of m4/ it includes (a header the compile writes itself is not there)."""
    found, todo = [], [name]
    while todo:
        n = todo.pop(0)
        if n not in found and os.path.exists(os.path.join(M4, n)):
            found.append(n)
            with open(os.path.join(M4, n), encoding="utf-8") as f:
                todo += re.findall(r'^\s*#include "([\w.]+)"', f.read(), re.M)
    return sorted(found)


def inputs():
    """What compiling the parts now would read: {"module" / "looks": {"sources": {file: MD5}, "command": MD5}}."""
    import browse
    import look_panel as lp
    _, flags, names = browse.command()
    flags = [f.replace(M4, "m4") for f in flags]
    text = lambda *a: md5(json.dumps(a).encode())       # noqa: E731
    files = lambda names: {n: _source(os.path.join(HERE, n)) for n in names}    # noqa: E731
    return {"module": {"sources": files("m4/" + n for n in includes("browse.c")),
                       "command": text(flags, list(names), browse.BASE, browse.LD)},
            "looks": {"sources": files(["look_panel.py", "m4/look_panel_far.bin"] +
                                       ["m4/" + n for n in includes("look_panel.c")]),
                      "command": text(lp.browsing_defs(), lp.header(lp.prebuilt_tables()))}}


def stale():
    """What changed since the files were made: the sources' names, "the module's command" or "the looks' command"."""
    was, now = manifest()["inputs"], inputs()
    out = []
    for part in now:
        a, b = was[part]["sources"], now[part]["sources"]
        out += [n for n in sorted(set(a) | set(b)) if a.get(n) != b.get(n)]
        if was[part]["command"] != now[part]["command"]:
            out.append(f"the {part}'s command" if part == "module" else "the looks' command")
    return sorted(set(out))


def compiled():
    """Every part compiled now -> ({part: (address, bytes)}, the module's symbols)."""
    import browse
    import look_panel as lp
    code, syms = browse.compiled()
    return dict({"module": (browse.BASE, code)}, **dict(zip(LOOKS, zip((lp.VA, lp.FAR_VA), lp.browsing())))), syms


def prebuild():
    import metro_prebuilt
    parts, syms = compiled()
    for name, (_, data) in parts.items():
        with open(os.path.join(M4, FILES[name]), "wb") as f:
            f.write(data)
    man = {"parts": {n: {"file": FILES[n], "at": hex(at), "md5": md5(data)} for n, (at, data) in parts.items()},
           "zig": metro_prebuilt.zig_version(), "symbols": {k: hex(v) for k, v in sorted(syms.items())}, "inputs": inputs()}
    with open(MANIFEST, "w", newline="\n") as f:
        f.write(json.dumps(man, indent=1) + "\n")
    print(f"wrote {MANIFEST}: " + ", ".join(f"{FILES[n]} {len(data)} B" for n, (_, data) in parts.items()))


def check():
    """Every part compiled again == the committed file; returns the names of the files that differ."""
    import metro_prebuilt
    man, zig = manifest(), metro_prebuilt.zig_version()
    if zig != man["zig"]:
        raise SystemExit(f"m4/browse.json's parts were made with zig {man['zig']}, this is {zig}: the same source gives other "
                         f"bytes. For --check: pip install ziglang=={man['zig']}")
    parts, syms = compiled()
    bad = [FILES[n] for n, (at, data) in parts.items() if data != _load(n) or hex(at) != man["parts"][n]["at"]]
    return bad + (["browse.json"] if syms != module()[1] or stale() else [])


if __name__ == "__main__":
    if sys.argv[1:] == ["--prebuild"]:
        prebuild()
    elif sys.argv[1:] == ["--check"]:
        differ = check()
        sys.exit(f"differs from a fresh compile: {', '.join(differ)}" if differ else print("every part is a fresh compile's"))
    else:
        sys.exit("usage: browse_prebuilt.py --prebuild | --check")
