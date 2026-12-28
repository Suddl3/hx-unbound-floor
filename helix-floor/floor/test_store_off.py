#!/usr/bin/env python3
"""A builder mix without the captures store plays captures from the User IR slots. The image is the web builder's
build of mix SPMNLV (no C, so no store): `build_floor2.py --mix SPMNLV`, Look A and live look included.

  - test_reference: the image's MD5 is the worker's REFERENCE["SPMNLV"] (floor-web/floor-worker.js), so the image tested
    here is the one the page builds.
  - test_identify_table: the editor info module (command 0x4f) in Entry 0 is the base one, not the store's variant,
    and its table is exactly fmt / blocks / feat / ver (unbound_info.unpack_table): no `store` key, no "store",
    "store_emmc", "store_debug" or "afb" in feat; none of the store's modules (m4/nam_store_*.bin, the feed hosts
    m4/nam_afb*.bin) is in Entry 0.
  - test_entry2_reads_user_ir_slots: in Entry 2's code blocks, n_chk's two instructions (`R1 = IR_FLAG`,
    `R2 = IR_TOP`) are the User IR slots' (nam_floor.lite_words(False)), once each; the Lite pool's are absent.
  - test_kernel_is_the_images: the kernel built with the image's kernel flags (KERNEL_FLAGS, NAM_LITE_POOL unset) at
    the image's tables base (the read-only tables at the end of Entry 5's Blob 0): every PM word of it is in Entry 2
    at its address, n_chk's two among them.
  - test_ir_slot_capture_plays: that kernel in the simulator (lite_pool_proof.py's "layers" case in mode "ir", in a
    child): captures written into User IR slots by a model of the stock DSP's 0xF0 store (data, then the slot's flag)
    play bit for bit against the reference on the NAM A2 Lite, Lite 16 / Lite 14 and Pedal blocks (test_nam_layers),
    with a different capture (a decoy) in the Lite pool at the same slot: the kernel reads the IR slots and never the
    pool. (The rig's kernel is built with the rig's instance bounds; the layout is the same.)

The image: HX_STORE_OFF_IMAGE (an SPMNLV .hxf), else `build_floor2.py --mix SPMNLV` builds one from HX_FLOOR_HXF into
TEMP (several minutes; the stage folder is removed after). usage: python test_store_off.py [-k name]   (run directly)"""
import atexit
import hashlib
import json
import os
import re
import struct
import shutil
import subprocess
import sys
import tempfile
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from upstream import TOOLS  # noqa: E402
sys.path.insert(0, TOOLS)
import hxf  # noqa: E402
import hxf_ram  # noqa: E402
import l6ia  # noqa: E402

PY = sys.executable
MIX = "SPMNLV"
WORKER = os.path.join(HERE, "..", "..", "floor-web", "floor-worker.js")
# the kernel flags of a P mix (build_floor2.MIX_BASE_ENV and MIX_TOGGLE_ENV["P"]: lite_pool_proof.CASES["layers"])
KERNEL_FLAGS = dict(NAM_KERNEL="nam_floor5", NAM_MAX_BLOCKS="16", NAM_DIAG="1", NAM_PAIR="1", NAM_NOSENT="1",
                    NAM_LB_B0="2", NAM_DSP_COST="3250", NAM_PEDAL="1", NAM_LAYERS="1")
LDR_NW = {5: lambda c: ((c + 1) & ~1) * 3 // 2, 4: lambda c: c, 3: lambda c: (c + 1) // 2,
          6: lambda c: c * 2, 0: lambda c: 384, 10: lambda c: c, 9: lambda c: c,
          1: lambda c: 0, 2: lambda c: 0}       # payload words per block tag (stage_kernel.LDR_NW; 1, 2: zero fills)


class Skip(Exception):
    pass


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "LOOK_", "FN6"))}
    env.update(extra, PYTHONUTF8="1")
    return env


def temp_dir(prefix):
    """A temporary folder, deleted when the process ends (the tests share the built image until then)."""
    d = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def build_image():
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock or not os.path.exists(stock):
        raise Skip("set HX_STORE_OFF_IMAGE (an SPMNLV build) or HX_FLOOR_HXF (to build one)")
    out_dir = temp_dir("store_off_")
    out, stage = os.path.join(out_dir, f"{MIX}.hxf"), os.path.join(out_dir, "stage")
    r = subprocess.run([PY, os.path.join(HERE, "build_floor2.py"), stock, "--mix", MIX, "-o", out], cwd=HERE,
                       capture_output=True, text=True, env=clean_env(NAM_STAGE_DIR=stage), timeout=1800)
    assert r.returncode == 0 and os.path.isfile(out), f"--mix {MIX}: {r.stdout[-2000:]}{r.stderr[-2000:]}"
    shutil.rmtree(stage, ignore_errors=True)             # (the unpacked stock stages)
    return out


_IMAGE = []


def image():
    """The image's L6IA entries (payload bytes), its path first."""
    if not _IMAGE:
        path = os.environ.get("HX_STORE_OFF_IMAGE") or build_image()
        raw = open(path, "rb").read()
        data = zlib.decompress([b for c, _, _, b in hxf._chunks(raw) if c == b"data"][0])
        _IMAGE.append((path, [data[e["payload_off"]: e["payload_off"] + e["payload_len"]] for e in l6ia.parse(data)]))
        print(f"  image {path}")
    return _IMAGE[0]


def entry0_segments():
    return hxf_ram.app_segments(l6ia.swap32(image()[1][0]))[0]


def find(segs, code):
    """The addresses where code's bytes are in Entry 0's segments."""
    out = []
    for a, b in segs:
        k = b.find(code)
        while k >= 0:
            out.append(a + k)
            k = b.find(code, k + 1)
    return out


def entry2_pm():
    """Entry 2's INIT_L48 instructions: {PM address: 48-bit word}."""
    e2 = image()[1][2]
    w = struct.unpack("<%dI" % (len(e2) // 4), e2)
    out, i = {}, 384
    while i + 3 <= len(w):
        tag, cnt, addr = w[i:i + 3]
        if tag == 0:
            break
        n = LDR_NW[tag](cnt)
        if tag == 5:
            b = struct.pack("<%dI" % n, *w[i + 3:i + 3 + n])
            for j in range(cnt):
                assert addr + j not in out, f"PM {addr + j:#x} loaded twice"
                out[addr + j] = int.from_bytes(b[6 * j:6 * j + 6], "little")
        i += 3 + n
    return out


# ------------------------------------------------------------------ the tests
def test_reference():
    src = open(WORKER, encoding="utf-8").read()
    ref = dict(re.findall(r'"([SPMNLCFIVK]*)": "([0-9a-f]{32})"', src.split("var REFERENCE = {")[1].split("};")[0]))
    if set(ref[MIX]) == {"0"}:
        raise Skip(f"REFERENCE[{MIX!r}] is not built yet (helix-floor/scripts/builder_references.py)")
    path = image()[0]
    got = hashlib.md5(open(path, "rb").read()).hexdigest()
    assert got == ref[MIX], f"{path}: {got}, the worker's REFERENCE[{MIX!r}] is {ref[MIX]}"
    print(f"  {got}: the worker's REFERENCE[{MIX!r}]")


def test_identify_table():
    import unbound_info as U
    segs = entry0_segments()
    import settings
    with_set = hxf_ram.seg_read(segs, settings.LIMITS, 4) == settings.tramp(0)[:4]      # (a build with the settings module)
    code, syms = U.load(False, with_set)
    at = find(segs, code[:syms["ui_impl"]])
    assert len(at) == 1, f"the info module's code at {[hex(a) for a in at]} (want once)"
    va = at[0]
    impl, n = struct.unpack("<II", hxf_ram.seg_read(segs, va + syms["ui_impl"], 8))
    raw = hxf_ram.seg_read(segs, va + syms["ui_table"], n)
    by_env, U.with_set = U.with_set, lambda: with_set    # (the image says which reply it has, not this process's switches)
    try:
        blocks, feat = U.unpack_table(raw)              # (asserts the keys are exactly fmt, blocks, feat, ver)
    finally:
        U.with_set = by_env
    assert b"store" not in raw, "the word store in the 0x4f table"
    bad = [f for f in feat if f.startswith("store") or f == "afb"]
    assert not bad, f"the store's features in feat: {bad}"
    for set_ in (False, True):
        fcode, _ = U.load(True, set_)                   # the store's variants of the module
        assert not find(segs, fcode[:64]), "the store's info module variant is in Entry 0"
    m4 = os.path.join(HERE, "m4")
    for name in sorted(os.listdir(m4)):
        if name.endswith(".bin") and name.startswith(("nam_store_", "nam_afb")):
            body = open(os.path.join(m4, name), "rb").read()
            assert not find(segs, body[:64]), f"{name} is in Entry 0"
    print(f"  0x4f module at {va:#x}: {len(raw)} B table, feat {feat}, {len(blocks)} blocks")


def test_entry2_reads_user_ir_slots():
    import nam_floor as NF                              # (lite_words does not depend on the environment)
    pm = entry2_pm()
    slots, pool = NF.lite_words(False), NF.lite_words(True)
    for k, name in enumerate(("R1 = IR_FLAG", "R2 = IR_TOP")):
        at = [a for a, x in pm.items() if x == slots[k]]
        assert len(at) == 1, f"n_chk's {name} for the User IR slots at {[hex(a) for a in at]} (want once)"
        assert not [a for a, x in pm.items() if x == pool[k]], f"n_chk's {name} for the Lite pool is in Entry 2"
        print(f"  {name}: the User IR slots' at PM {at[0]:#x}")


_KERNEL = r"""
import json, os, struct, sys
here, e5_path = sys.argv[1], sys.argv[2]
sys.path.insert(0, here)
import stage_kernel as SK, nam_floor as NF, sasm
assert not NF.LITE_POOL
e5 = open(e5_path, "rb").read()
_, b0_len, _ = SK.blob0_tail(e5)
end = SK.BLOB0_BASE + b0_len           # the image's Blob 0 ends with the kernel's read-only tables (stage_kernel put
asm, lay = SK.nam_floor.build(tables_base=end)   # them after the stock Blob 0): their base is their length before it
asm, lay = SK.nam_floor.build(tables_base=end - (lay.ddr2_to - end))
assert lay.ddr2_to == end
secs, _ = sasm.assemble(asm, "k.asm")
print("OUT " + json.dumps({s.addr + i: w for s in secs if s.kind == "pm" for i, w in enumerate(s.words)}))
"""


def test_kernel_is_the_images():
    path, ents = image()
    e5 = os.path.join(temp_dir("store_off_e5_"), "e5.bin")
    open(e5, "wb").write(l6ia.swap32(ents[5]))
    r = subprocess.run([PY, "-c", _KERNEL, HERE, e5], cwd=HERE, capture_output=True, text=True,
                       env=clean_env(**KERNEL_FLAGS), timeout=1800)
    os.remove(e5)
    assert r.returncode == 0, r.stderr[-3000:]
    built = {int(k): v for k, v in json.loads([x for x in r.stdout.splitlines() if x.startswith("OUT ")][-1][4:]).items()}
    pm = entry2_pm()
    miss = [a for a in built if a not in pm]
    diff = [a for a in built if a in pm and pm[a] != built[a]]
    assert not miss and not diff, f"the kernel's PM words: {len(miss)} not loaded, {len(diff)} differ " \
                                  f"(first {[hex(a) for a in (miss + diff)[:4]]})"
    import nam_floor as NF
    assert set(NF.lite_words(False)) <= set(built.values()), "n_chk's IR-slot words not in the kernel"
    print(f"  {len(built)} PM words of the kernel ({', '.join(f'{k}={v}' for k, v in KERNEL_FLAGS.items())}) "
          f"equal Entry 2's")


def test_ir_slot_capture_plays():
    out = os.path.join(temp_dir("store_off_play_"), "layers_ir.json")
    r = subprocess.run([PY, os.path.join(HERE, "lite_pool_proof.py"), "--case", "layers", "--mode", "ir", "--out", out],
                       cwd=HERE, capture_output=True, text=True, env=clean_env(**KERNEL_FLAGS), timeout=3600)
    assert r.returncode == 0, f"{r.stdout[-3000:]}{r.stderr[-3000:]}"
    res = json.load(open(out))
    os.remove(out)
    main = res["main"]
    assert res["kernelcheck"] == "PASS", res
    assert main["reads"]["ir"] > 0, f"the kernel read nothing in the User IR slots: {main['reads']}"
    assert main["reads"]["pool"] == 0, f"the kernel read the Lite pool: {main['reads']}"
    assert main["calls"] > 0
    print(f"  {main['calls']} block calls bit for bit (test_nam_layers: A2 Lite, Lite 16 / 14, Pedal); reads "
          f"{main['reads']}; switch words {res['bytes']['diff']}")


TESTS = [test_reference, test_identify_table, test_entry2_reads_user_ir_slots, test_kernel_is_the_images,
         test_ir_slot_capture_plays]


def run(tests, argv):
    sel = argv[argv.index("-k") + 1] if "-k" in argv else None
    passed = failed = skipped = 0
    for t in tests:
        if sel and sel not in t.__name__:
            continue
        t0 = time.time()
        try:
            t()
            passed += 1
            print(f"PASS {t.__name__} ({time.time() - t0:.1f} s)")
        except Skip as e:
            skipped += 1
            print(f"SKIP {t.__name__}: {e}")
        except Exception as e:                          # noqa: BLE001
            failed += 1
            import traceback
            traceback.print_exc()
            print(f"FAIL {t.__name__}: {type(e).__name__}: {e}")
    print(f"{passed} passed, {failed} failed" + (f", {skipped} skipped" if skipped else ""))
    return failed


if __name__ == "__main__":
    sys.exit(1 if run(TESTS, sys.argv) else 0)
