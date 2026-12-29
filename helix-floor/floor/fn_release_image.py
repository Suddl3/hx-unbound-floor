#!/usr/bin/env python3
"""The two images the tests run on: the page's builds (PAGE_MIXES: SMNLFIV, the all-in-one with NAM Full and the store, and
SPMNLV, without the store), this tree's build_floor2.py --mix from the stock .hxf, without the debug overlay. The tests take
an image's Entry 0 bytes and the addresses its companion json records (LOCK, FN6C) from it, never from an earlier image.

    HX_FN_IMAGE        an SMNLFIV image built with build_floor2.py --mix (an .hxf with its <hxf>.fn2.json beside it): used
                       as it is, nothing is built. Set, it must be one (check_image): a missing file or json, a json of
                       another file, another variant or an overlay-on (debug) build fails every test that needs the image
                       (BadImage), never a skip
    HX_STORE_OFF_IMAGE the same for SPMNLV (an .hxf with its .live.json beside it)
    HX_FLOOR_HXF       the stock .hxf: each image is built from it once and kept (below); without it (and without the
                       image's own variable) the tests that need the image skip (Missing)
    HX_FN_IMAGE_FULL_ONLY=1  HX_FN_IMAGE is the Full-only fallback (NAM_FN_FULL_ONLY=1): lite() takes it (and refuses a lite one)

A kept image: helix-floor/build/fn_test_image/<key>-<mix>/ (gitignored): the .hxf, its json files, build.log, audit.log (the
files its build opened: AUDIT) and, with NAM Full, checked.l6ia. The key is a hash of the stock .hxf's MD5 and every source file
of the build (helix-floor/floor, helix-floor/names and tools/, the tests and the caches aside), so a changed source builds it
again (a few minutes, on first use only); other keys' folders are removed then. The build runs with this process's
environment minus build_floor2.MIX_SHELL's (NAM_*, LOOK_*, FN6*, METRO*, BROWSE*), so a test's own settings never reach it:
the image's Full table is the release's blank one whatever this process's NAM_FULL_A2 (a debug build's capture).

    page(mix)    that mix's image (.hxf); page_data / page_entry0 / page_live / page_log: its L6IA bytes, its Entry 0
                 (swapped), its .live.json, its build's log
    checked()    SMNLFIV's L6IA file as NAM Full's own checks read it: before the DSP rewrites, the boot screen, Look A, the
                 NAM features, the metronome and browsing settings go on (build_floor2.py --keep-preopt)
    check_image  the checks on an image: its json beside it, VARIANT FN6c, hxf_md5 == the file's, a release build
                 (FN6C.IMAGES.carve.release: the debug build carves no runs)
    path()       the SMNLFIV image (.hxf): page("SMNLFIV"), check_image'd
    data()       its L6IA bytes
    info()       its companion json (<hxf>.fn2.json)
    entry0()     its Entry 0 (swapped)
    segments()   Entry 0's segments [(address, bytes)]
    lock()       the json's LOCK (the lock module's base, the route addresses it is built with, the ids)
    arm()        the json's FN6C.ARM (the FN6c ARM tail: the info module, the placement)
    lite()       the image's form (ARM lite: the lite store), checked against the release profile's (fn_profile.RELEASE):
                 a test of the release never runs on a Full-only image unnoticed (BadImage) unless HX_FN_IMAGE_FULL_ONLY=1"""
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.normpath(os.path.join(HERE, "..", ".."))
CHECKED = "checked.l6ia"
CACHE = os.path.normpath(os.path.join(HERE, "..", "build", "fn_test_image"))
FULL, OFF = PAGE_MIXES = ("SMNLFIV", "SPMNLV")              # NAM Full and the store; captures in User IR slots
GIVEN = {FULL: "HX_FN_IMAGE", OFF: "HX_STORE_OFF_IMAGE"}
SHELL = ("NAM_", "LOOK_", "FN6", "METRO", "BROWSE")
SOURCES = (os.path.join(TOP, "helix-floor", "floor"), os.path.join(TOP, "helix-floor", "names"), os.path.join(TOP, "tools"))
SKIP_DIRS = ("__pycache__", "auto", ".pytest_cache")
_C = {}
# Every process of a build runs with this sitecustomize on PYTHONPATH: it logs each file opened for reading or writing
# (but Python sources) with the calling stack's files, each Python source or bytecode file opened (a module loaded,
# also one a stage drops later), and at exit every loaded module's file.
AUDIT = r'''
import atexit, os, sys
_LOG = os.environ.get("HX_AUDIT_LOG")
_IN = [False]


def _w(kind, a, b=""):
    fd = os.open(_LOG, os.O_WRONLY | os.O_APPEND | os.O_CREAT)
    try:
        os.write(fd, (f"{kind}\t{os.getpid()}\t{a}\t{b}\n").encode("utf-8"))
    finally:
        os.close(fd)


def _hook(ev, args):
    if ev != "open" or not _LOG or _IN[0]:
        return
    _IN[0] = True
    try:
        p = args[0]
        if isinstance(p, int) or not isinstance(p, (str, bytes, os.PathLike)):
            return
        p = os.path.abspath(os.fsdecode(p))
        if p.endswith((".py", ".pyc")):
            _w("mod", p, "(opened)")
            return
        if p.endswith((".pyd", ".dll")) or os.path.normcase(p) == os.path.normcase(_LOG):
            return
        fr, f = [], sys._getframe(1)
        while f is not None:
            fr.append(f.f_code.co_filename)
            f = f.f_back
        _w("open", p, "|".join(fr))
    except Exception:
        pass
    finally:
        _IN[0] = False


def _mods():
    _IN[0] = True
    for name, m in list(sys.modules.items()):
        p = getattr(m, "__file__", None)
        if p:
            _w("mod", os.path.abspath(p), name)


if _LOG:
    sys.addaudithook(_hook)
    atexit.register(_mods)
'''


class Missing(Exception):
    """No image and no stock .hxf to build it from (the tests turn this into their SKIP)."""


class BadImage(AssertionError):
    """HX_FN_IMAGE (or a kept image) is not a release FN6c image: a failure, never a skip."""


def md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()


def source_key(stock):
    """The cache key: the stock .hxf's MD5 and every build source file's path and bytes."""
    h = hashlib.sha256(f"{md5(stock)}\n".encode())
    for top in SOURCES:
        for d, dirs, files in os.walk(top):
            dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
            for f in sorted(files):
                if f.startswith("test_") or f.endswith((".pyc", ".md")) or f == os.path.basename(__file__):
                    continue
                p = os.path.join(d, f)
                h.update(os.path.relpath(p, TOP).replace(os.sep, "/").encode() + b"\0")
                h.update(open(p, "rb").read())
    return h.hexdigest()[:16]


def build_env(stage):
    env = {k: v for k, v in os.environ.items() if not k.startswith(SHELL)}
    env.update(PYTHONUTF8="1", NAM_STAGE_DIR=stage)
    return env


def check_image(hxf, what):
    """hxf is a release FN6c image: its .fn2.json beside it, VARIANT FN6c, the json's hxf_md5 == the file's MD5 and
    FN6C.IMAGES.carve.release true (an overlay-on build records false). BadImage naming `what` and hxf otherwise."""
    if not os.path.isfile(hxf):
        raise BadImage(f"{what}={hxf}: no such file")
    if not os.path.isfile(hxf + ".fn2.json"):
        raise BadImage(f"{what}={hxf}: no {os.path.basename(hxf)}.fn2.json beside it (not a build_floor2.py output)")
    try:
        j = json.load(open(hxf + ".fn2.json"))
    except ValueError as e:
        raise BadImage(f"{what}={hxf}: its .fn2.json is not JSON ({e})")
    if j.get("VARIANT") != "FN6c":
        raise BadImage(f"{what}={hxf}: VARIANT {j.get('VARIANT')!r}, not an FN6c image")
    if j.get("hxf_md5") != md5(hxf):
        raise BadImage(f"{what}={hxf}: its .fn2.json is another file's (hxf_md5 {j.get('hxf_md5')}, the file's "
                       f"{md5(hxf)})")
    release = j.get("FN6C", {}).get("IMAGES", {}).get("carve", {}).get("release")
    if release is not True:
        raise BadImage(f"{what}={hxf}: not a release build (FN6C.IMAGES.carve.release {release!r}: an overlay-on "
                       "build)")
    return j


def _kept(out):
    return os.path.isfile(out) and (os.path.isfile(out + ".live.json") or os.path.isfile(out + ".fn2.json"))


def _pid_alive(pid):
    """Whether a process with this pid is running (Windows: OpenProcess and its exit code; elsewhere: signal 0)."""
    if os.name == "nt":
        import ctypes
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        k.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k.OpenProcess(0x1000, 0, pid)                  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5            # access denied: it exists
        try:
            code = ctypes.c_uint32()
            return bool(k.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259     # STILL_ACTIVE
        finally:
            k.CloseHandle(h)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:                                        # (PermissionError: it exists)
        return True
    return True


def _lock_pid(lock):
    """The pid its owner wrote into the lock folder, or None (not written yet, or unreadable)."""
    try:
        return int(open(os.path.join(lock, "pid")).read().strip())
    except (OSError, ValueError):
        return None


def _release(key):
    """Remove the build lock of image `key` (already gone is fine: a waiter may have taken a dead owner's)."""
    shutil.rmtree(os.path.join(CACHE, f"{key}.lock"), ignore_errors=True)


def _one_builder(key, out, stale=3900):
    """True once this process holds the build lock of image `key` (a folder beside the image's, with the owner's pid in
    it: one builder at a time, e.g. the workers of a pytest-xdist run; the others wait and then find the kept image:
    False). The lock of an owner that is no longer running (a killed build) is removed at once; any lock older than
    `stale` seconds (the build's timeout and a margin) is removed too, whatever its pid (a killed owner's pid may belong
    to another process by now). A wait says so on stderr."""
    import time
    lock = os.path.join(CACHE, f"{key}.lock")
    os.makedirs(CACHE, exist_ok=True)
    told = False
    while True:
        try:
            os.mkdir(lock)
            try:
                with open(os.path.join(lock, "pid"), "w") as f:
                    f.write(str(os.getpid()))
            except BaseException:
                _release(key)
                raise
            return True
        except FileExistsError:
            pass
        if _kept(out):
            return False
        pid = _lock_pid(lock)
        try:
            if (pid is not None and not _pid_alive(pid) and _lock_pid(lock) == pid) or \
                    time.time() - os.path.getmtime(lock) > stale:
                shutil.rmtree(lock)
                continue
        except OSError:
            pass
        if not told:
            told = True
            print(f"fn_release_image: waiting for the build lock {lock} (owner pid {pid}) to finish or its owner to "
                  "stop", file=sys.stderr, flush=True)
        time.sleep(2)


def _build(stock, key, mix, out):
    """Build `mix` into CACHE/<key>-<mix> (its name in `out`'s folder), under the audit hook."""
    kept = os.path.dirname(out)
    tmp = f"{kept}.tmp{os.getpid()}"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(os.path.join(tmp, "audit"))
    with open(os.path.join(tmp, "audit", "sitecustomize.py"), "w", encoding="utf-8") as f:
        f.write(AUDIT)
    stage, img = os.path.join(tmp, "stage"), os.path.join(tmp, os.path.basename(out))
    env = build_env(stage)
    env["HX_AUDIT_LOG"] = os.path.join(tmp, "audit.log")
    env["PYTHONPATH"] = os.pathsep.join(x for x in (os.path.join(tmp, "audit"), env.get("PYTHONPATH")) if x)
    print(f"    fn_release_image: building {mix} ({key}; build_floor2.py --mix, a few minutes)", file=sys.stderr, flush=True)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_floor2.py"), stock, "--mix", mix, "--keep-preopt", "-o", img],
                       env=env, cwd=HERE, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0 or not _kept(img):
        raise AssertionError(f"the {mix} build failed (rc {r.returncode}):\n{r.stdout[-2000:]}\n"
                             f"{r.stderr[-3000:]}")
    with open(os.path.join(tmp, "build.log"), "w", encoding="utf-8") as f:
        f.write(r.stdout + r.stderr)
    if os.path.isfile(os.path.join(stage, "floor2_s4.l6ia.preopt")):
        os.replace(os.path.join(stage, "floor2_s4.l6ia.preopt"), os.path.join(tmp, CHECKED))
    shutil.rmtree(stage, ignore_errors=True)
    for f in os.listdir(CACHE):                   # other keys' images (another process's build in progress kept)
        if not f.startswith(key) and ".tmp" not in f and ".lock" not in f:
            shutil.rmtree(os.path.join(CACHE, f), ignore_errors=True)
    if os.path.isdir(kept):                       # (another process kept it meanwhile)
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        os.replace(tmp, kept)


def page(mix):
    """The page's image of `mix` (PAGE_MIXES), an .hxf: its variable (GIVEN), else the kept one for this tree (built when
    absent)."""
    if ("page", mix) in _C:
        return _C["page", mix]
    out = os.environ.get("HX_FN_IMAGE") if mix == FULL else os.environ.get("HX_STORE_OFF_IMAGE")
    if out:
        if mix == FULL:
            check_image(out, GIVEN[mix])
        elif not os.path.isfile(out) or not os.path.isfile(out + ".live.json"):
            raise BadImage(f"{GIVEN[mix]}={out}: no such file, or no .live.json beside it")
    else:
        stock = os.environ.get("HX_FLOOR_HXF")
        if not (stock and os.path.isfile(stock)):
            raise Missing("HX_FLOOR_HXF (the stock .hxf the page's images are built from) is not set")
        src = source_key(stock)
        key = f"{src}-{mix}"
        out = os.path.join(CACHE, key, f"Helix_Floor_v3.80.0_UNBOUND_{mix}.hxf")
        if not _kept(out):
            if _one_builder(key, out):
                try:
                    if not _kept(out):                # (another process kept it between the two looks)
                        _build(stock, src, mix, out)
                finally:
                    _release(key)
        if mix == FULL:
            check_image(out, "the kept image")
    _C["page", mix] = out
    return out


def prebuild():
    """Both page images, built at the same time where they are missing -> {mix: path}. (Each is one process.)"""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(len(PAGE_MIXES)) as pool:
        return dict(zip(PAGE_MIXES, pool.map(page, PAGE_MIXES)))


def page_data(mix):
    if ("data", mix) not in _C:
        sys.path.insert(0, os.path.join(TOP, "tools"))
        import patch_amp as pa
        _C["data", mix] = pa.load_l6ia_from_any(page(mix))[0]
    return _C["data", mix]


def page_entry0(mix):
    if ("e0", mix) not in _C:
        data = page_data(mix)
        import patch_amp as pa
        _C["e0", mix] = pa.get_entry_swapped(data, 0)
    return _C["e0", mix]


def page_live(mix):
    return json.load(open(page(mix) + ".live.json"))


def _beside(mix, name):
    p = os.path.join(os.path.dirname(page(mix)), name)
    if not os.path.isfile(p):
        raise BadImage(f"{page(mix)}: no {name} beside it (fn_release_image keeps it with an image it builds)")
    return p


def page_log(mix):
    return open(_beside(mix, "build.log"), encoding="utf-8").read()


def checked():
    return _beside(FULL, CHECKED)


def path():
    """The SMNLFIV image's .hxf."""
    return page(FULL)


def data():
    return page_data(FULL)


def info():
    if "info" not in _C:
        _C["info"] = json.load(open(path() + ".fn2.json"))
        assert _C["info"].get("VARIANT") == "FN6c", f"{path()}: not an FN6c image ({_C['info'].get('VARIANT')})"
    return _C["info"]


def entry0():
    return page_entry0(FULL)


def segments():
    """Entry 0's segments [(address, bytes)] (the header's count at byte 16, each segment's (length, address, next))."""
    if "segs" not in _C:
        b = entry0()
        out, off = [], 0x34
        for _ in range(struct.unpack_from("<I", b, 16)[0]):
            slen, dst, nxt = struct.unpack_from("<3I", b, off)
            out.append((dst, bytes(b[off + 12:off + 12 + slen])))
            off = nxt
        _C["segs"] = out
    return _C["segs"]


def lock():
    """The json's LOCK: base, end, wrap, pre, route, shadow, st_add, st_del, st_ins, st_rin, full_pid, engine_pid, own,
    the module's labels (g1n, scan0, hold, ...)."""
    return info()["LOCK"]


def arm():
    """The json's FN6C.ARM: info_module, info_size, tail, end, place, sizes, store, afb, boot_site."""
    return info()["FN6C"]["ARM"]


def lite():
    """The image's form: True for the lite store (ARM lite), False for the Full-only form. It must be the release profile's
    (fn_profile.RELEASE's NAM_STORE_LITE), else BadImage; with HX_FN_IMAGE_FULL_ONLY=1 it must be the Full-only form instead."""
    import fn_profile
    have = bool(arm().get("lite"))
    full_only = os.environ.get("HX_FN_IMAGE_FULL_ONLY") == "1"
    want = False if full_only else fn_profile.RELEASE.get("NAM_STORE_LITE") == "1"
    if have != want:
        form = "lite" if have else "Full-only"
        raise BadImage(f"{path()}: the image is the {form} form, the release profile's is "
                       f"{'Full-only' if not want else 'lite'}" + (" (HX_FN_IMAGE_FULL_ONLY=1 asks for the Full-only fallback)" if full_only else
                       " (set HX_FN_IMAGE_FULL_ONLY=1 to test the Full-only fallback image)"))
    return have
