#!/usr/bin/env python3
"""The browser builder's reference builds (floor-web/floor-worker.js REFERENCE): rebuild the SHORT LIST of mixes
(REFERENCE_MIXES below) on a PC and write their MD5s, and the fingerprint of the files the builds read
(INPUTS_SHA256), into the worker.

  python builder_references.py STOCK.hxf [--out DIR] [--check] [-n N]
                                                    build the short list (14 mixes, about 6 minutes with 4 at once)
                                                    from the stock Floor 3.80.0 file, N at once (into DIR, default
                                                    build/references), and write them (and the builder-mixes table of
                                                    docs/firmware_map.json and FIRMWARE_MAP.md); --check only compares
                                                    them with the table and writes nothing
  python builder_references.py STOCK.hxf --all [--out DIR] [-n N]
                                                    a one-off audit: build every mix the worker can build
                                                    (build_floor2.page_mixes(), 196, about 32 minutes) and print their
                                                    MD5s; compares the short list's with the table, writes nothing
  python builder_references.py --check              only check that the fingerprint is current

The worker builds every mix; the page asks for four of them (SMNLFIV, SPMNLV, each with or without K), all on the short list. Only the short
list is checked against a PC build.
A mix is built as the table says: build_floor2.py <stock> --mix <mix>, the worker's environment (BASE_ENV, the toggles'
TOGGLE_ENV (C is the "store" toggle; F has it too), FULL_DROPS for F, the DSP rewrites, NAM_SPLASH for S, Look A for L;
V is the "live" toggle, K the "key" one), each in a
process and stage folder of its own (build_mixes_parallel.py). The fingerprint covers every file the worker fetches
(SOURCES, FULL_SOURCES, NAMES_CSV, SPLASH, read from the worker itself) and build_floor2.py, with git's line endings,
and the worker's BASE_ENV, TOGGLE_ENV, NAM_FEATURES and namFeatures: every mix's inputs, not only the short list's; tests/test_floor_web_build.py
fails when it no longer matches, as the table is then stale."""
import hashlib
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORKER = os.path.join(ROOT, "floor-web", "floor-worker.js")
FLOOR = os.path.join(ROOT, "helix-floor", "floor")
sys.path.insert(0, os.path.join(ROOT, "tools"))


def worker_text():
    return open(WORKER, encoding="utf-8").read()


def block(text, name):
    return text.split(f"var {name} ")[1].split("};" if not name.endswith("SOURCES") else "];")[0]


def inputs(text=None):
    """Every file the browser build reads, relative to the repository root (as the worker fetches them)."""
    text = text or worker_text()
    files = re.findall(r'"([\w/.-]+)"', block(text, "SOURCES"))
    files += re.findall(r'"([\w/.-]+)"', block(text, "FULL_SOURCES"))   # (NAM Full builds only)
    files += [re.search(rf'var {n} = "([^"]+)"', text).group(1) for n in ("NAMES_CSV", "SPLASH")]
    return files


def env_of(text=None):
    text = text or worker_text()
    base = dict(re.findall(r'(\w+): "([^"]*)"', block(text, "BASE_ENV")))
    toggles = {k: dict(re.findall(r'(\w+): "([^"]*)"', v))
               for k, v in re.findall(r'(\w+): \{([^}]*)\}', block(text, "TOGGLE_ENV"))}
    return base, toggles


def git_content(data):
    """The file as git stores it (a Windows checkout has CRLF in text files; GitHub Pages and CI have LF)."""
    return data if b"\0" in data[:8000] else data.replace(b"\r\n", b"\n")


PC_ROUTE = ["helix-floor/floor/build_floor2.py"]     # (the references' own route; the browser runs its stages itself)


def fingerprint(text=None):
    text = text or worker_text()
    h = hashlib.sha256()
    for rel in sorted(set(inputs(text) + PC_ROUTE)):
        h.update(rel.encode() + b"\0" + hashlib.sha256(git_content(open(os.path.join(ROOT, rel), "rb").read())).digest())
    base, toggles = env_of(text)
    h.update(repr((sorted(base.items()), sorted((k, sorted(v.items())) for k, v in toggles.items()))).encode())
    h.update(repr(nam_features_of(text)).encode())
    return h.hexdigest()


def nam_features_of(text=None):
    """The worker's NAM features: (NAM_FEATURES's variables, namFeatures's body: which options carry them)."""
    text = text or worker_text()
    return (sorted(re.findall(r'(\w+): "([^"]*)"', block(text, "NAM_FEATURES"))),
            re.search(r"function namFeatures\(o\) \{(.*?)\}", text, re.S).group(1).strip())


def recorded(text=None):
    text = text or worker_text()
    ref = dict(re.findall(r'"([SPMNLCFIVK]*)": "([0-9a-f]{32})"', block(text, "REFERENCE")))
    m = re.search(r'var INPUTS_SHA256 = "([0-9a-f]{64})"', text)
    return ref, m and m.group(1)


# The short list: the mixes REFERENCE holds (in the worker's order, mixes()): the page's four builds and the rest for developers
# and tests. The worker builds every mix but checks only these against a PC build, so a change to the firmware
# sources costs a 5-minute rebuild instead of 31. Chosen so that, between them, every option letter is on in one mix and
# off in another, all three store states (none, C, F) are built, and NAM Pedal (P) is built with and without the store:
#   ""         no option: the plain base build
#   M          the meter alone (tests/test_floor_settings.py's meter build)
#   SPMN       the options without Look A, live look, the filter and a store
#   C          the store alone: the Lite release (test_fn_release's MAIN_LITE_MD5)
#   SPMC       NAM Pedal with the store
#   F          NAM Full alone
#   SMNLF      NAM Full with the boot screen, meter, names and Look A (test_fn_release's WORKER_MIX)
#   SPMLI      the IR/NAM filter without a store, with NAM Pedal and Look A
#   MNLFI      NAM Full with the filter: the lite release with Look A (test_fn_release's LITE_RELEASE_MD5)
#   SPMNLV     the fullest no-store build (no room for I beside P and L without the store): the store-off build,
#              the page's with "Keep my captures in User IR slots" ticked
#   PMNLCIV    everything with the store (C) but the boot screen: the fullest non-Full layout
#   SMNLFIV    the all-in-one: every option NAM Full allows; the page's build
#   SPMNLVK, SMNLFIVK   the page's two builds with the Sidechain blocks
# TESTED (a mix run on a Floor) may only name short-list mixes (tests/test_floor_web_build.py).
REFERENCE_MIXES = ("", "M", "SPMN", "C", "SPMC", "F", "SMNLF", "SPMLI", "MNLFI", "SPMNLV", "PMNLCIV", "SMNLFIV", "SPMNLVK", "SMNLFIVK")


def page_mixes():
    """Every mix the worker can build, in its order (build_floor2.page_mixes, the one definition)."""
    sys.path.insert(0, FLOOR)
    import build_floor2
    return build_floor2.page_mixes()


def mixes():
    """The short list, in the page's order: the REFERENCE table's mixes."""
    return [m for m in page_mixes() if m in REFERENCE_MIXES]


def payload(path):
    import struct
    import hxf
    ch = {c: b for c, p, s, b in hxf._chunks(open(path, "rb").read())}
    return struct.unpack(">I", ch[b"HEAD"][16:20])[0], ch[b"HEAD"][20:36].hex()


def md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


def build(stock, mix_list, out_dir, log, n=None):
    """The mixes, as the table says (build_floor2.py --mix, the worker's environment), each in a process of its own
    (build_mixes_parallel.py, n at once); returns {mix: the .hxf's path}."""
    argv = [os.path.join(HERE, "build_mixes_parallel.py"), stock, "-o", out_dir,
            "--mix", ",".join(m or "none" for m in mix_list)] + (["-n", str(n)] if n else [])
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "LOOK_", "FN6"))}
    r = subprocess.run([sys.executable, *argv], cwd=ROOT, capture_output=True, text=True, env={**env, "PYTHONUTF8": "1"})
    log.write(f"{r.stdout}{r.stderr}\n")
    if r.returncode:
        sys.exit(f"a mix failed (build logs: {out_dir}):\n{r.stdout[-3000:]}{r.stderr[-3000:]}")
    return {m: os.path.join(out_dir, "Helix_Floor_v3.80.0_UNBOUND" + (f"_{m}" if m else "") + ".hxf") for m in mix_list}


def write(ref, fp):
    """REFERENCE rewritten whole, in the page's order (mixes()), and INPUTS_SHA256."""
    text = open(WORKER, encoding="utf-8", newline="").read()     # (keeps the checkout's line endings)
    head, rest = text.split("var REFERENCE", 1)
    table, tail = rest.split("};", 1)
    nl = "\r\n" if "\r\n" in table else "\n"
    table = table.split(nl)[0] + nl + "".join(f'  "{m}": "{ref[m]}",{nl}' for m in mixes())
    tail = re.sub(r'var INPUTS_SHA256 = "[0-9a-f]{64}"', f'var INPUTS_SHA256 = "{fp}"', tail, count=1)
    open(WORKER, "w", encoding="utf-8", newline="").write(head + "var REFERENCE" + table + "};" + tail)


def write_map(ref):
    """helix-floor/docs/firmware_map.json's builder_mixes (the REFERENCE table with TESTED's marks) and the table in
    FIRMWARE_MAP.md made from it (firmware_map.py doc)."""
    sys.path.insert(0, HERE)
    import firmware_map as fm
    tested = dict(re.findall(r'"([SPMNLCFIVK]*)": "([0-9a-f]{32})"', block(worker_text(), "TESTED")))
    m = fm.load()
    m["builder_mixes"] = [dict(mix=x, reference_md5=ref[x], tested_mark=tested.get(x) == ref[x]) for x in mixes()]
    fm.save(m)
    text, bad = fm.render_doc(m, open(fm.DOC, encoding="utf-8").read())
    with open(fm.DOC, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    assert not bad, bad


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stock", nargs="?")
    ap.add_argument("--out", default=os.path.join(ROOT, "build", "references"))
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--all", action="store_true", help="build every mix the worker can build (an audit: writes nothing)")
    ap.add_argument("-n", type=int, help="builds at once (build_mixes_parallel.py's default without it)")
    a = ap.parse_args()
    check, stock = a.check or a.all, a.stock and os.path.abspath(a.stock)
    ref, fp = recorded()
    now = fingerprint()
    if not stock:
        if not check:
            ap.error("give the stock Helix_Floor_v3.80.0_0x7d01f5efb.hxf (or --check alone)")
        if fp != now:
            sys.exit(f"the build inputs changed (fingerprint {now}, recorded {fp}): regenerate the references with "
                     "python helix-floor/scripts/builder_references.py <stock .hxf>")
        print("fingerprint current")
        return
    out_dir = os.path.abspath(a.out)
    os.makedirs(out_dir, exist_ok=True)
    new = {}
    t = time.time()
    with open(os.path.join(out_dir, "builds.log"), "w", encoding="utf-8") as log:
        paths = build(stock, page_mixes() if a.all else mixes(), out_dir, log, a.n)
    for mix, path in paths.items():
        new[mix] = md5(path)
        size, pmd5 = payload(path)
        same = ("same" if ref.get(mix) == new[mix] else f"was {ref.get(mix)}") if mix in ref else "(not on the short list)"
        print(f"{mix or '(none)':8} {new[mix]}  {os.path.getsize(path):>9} bytes  payload {size} md5 {pmd5}  {same}",
              flush=True)
    print(f"{len(new)} mixes in {time.time() - t:.0f} s")
    if check:
        bad = [m for m in mixes() if new[m] != ref.get(m)]
        if bad or fp != now:
            sys.exit(f"stale: mixes {bad}, fingerprint {'ok' if fp == now else 'changed'}")
        print("references current" + (f" ({len(new) - len(mixes())} more mixes built, not on the short list)"
                                         if a.all else ""))
        return
    write(new, now)
    write_map(new)
    print(f"wrote {len(new)} references and INPUTS_SHA256 {now} into floor-web/floor-worker.js, and the builder-mixes "
          "table into helix-floor/docs/firmware_map.json and FIRMWARE_MAP.md")


if __name__ == "__main__":
    main()
