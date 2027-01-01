"""NAM A2 Full capture (.nam) -> the store's "raw values v1" payload.

The value map, the template and both ids are derived at run time from the generator (nam_full2_floor.model_table),
never from an image file.

Public API
    to_raw_v1(nam_path) -> (bytes, {"layout", "vmap", "crc32", "cid", "name"})
    load_weights(nam_path) -> (weights, cid, name)
    value_map()   -> ValueMap (float / integer positions in the 13,495-word model table, the rolling-checksum runs)
    template()    -> the built-in table with every value word zeroed (list of 13,495 words)
    merge(template_words, raw) -> list of 13,495 words
    layout_id(table) -> int      vmap_id() -> int
    NamRawError (ValueError)     raised for every refused input

The model table (nam_full2_floor.model_table) is 13,495 u32 words: [MODEL_MAGIC, count, W[2] = 32-bit wrapping sum of
W[3..]] + range list + copy/fill items. A capture changes only its value words; every other word (the structure:
headers, counts, ranges, pattern fills, deadline words) is the same for every A2 8-channel capture.

Raw values v1 (the payload, 12,107 u32 words little-endian = 48,428 bytes)
    1. the 12,075 float words (the weights as the packer lays them out, IEEE-754 bit patterns) at the float positions,
       in table order;
    2. the 32 integer words at the integer positions, in table order: W[2] (table word 2), the 30 rolling-checksum
       reference sums (one per run of the run list that INIT copies to W_LIST), and S_WSUM_REF (the wrapping sum of
       the 30 references; the highest integer position). 1 + 30 + 1 = 32.
    The value positions are the 73 maximal runs of consecutive table positions covering those 12,107 words.

crc32 (dict key) = zlib.crc32 of the 48,428 payload bytes.
cid = sha256(.nam file bytes)[:16] (16 bytes). name = the model's metadata name if any, else the file stem, UTF-8,
at most 64 bytes.

layout id = the first 32 bits (int(sha1.hexdigest()[:8], 16)) of SHA-1 over the 13,495 table words as little-endian
u32 with every value word (float and integer positions, including W[2]) set to 0. It identifies the structure the
values are merged into. The self-check's limit is no part of it: the deadline words count as with fn1_layout.LIMIT_V1 and
the word that evens out their sum (SUM_WORD) as 0, so the id, like the sum, is the same in every release.

value-map id (vmap) = the first 32 bits (int(sha1.hexdigest()[:8], 16)) of SHA-1 over this little-endian u32 stream,
and only this:
    RAW_PACKING_VERSION (= 1, the layout of the raw payload above: floats then integers, table order, LE u32),
    TABLE_WORDS (13,495),
    number of float runs F, then F pairs (start position, length) of the maximal runs of consecutive float positions,
    number of integer words I, then the I integer positions in table order,
    number of rolling-checksum runs R, then R triples (sel, offset, count) of the weight words each run's sum
    covers (nam_full_floor.init_image runs, in checksum order).
It does not include the structure words, does not depend on any capture's values, and not on the image or the
firmware version.

Value positions: integers are found by walking the table's items (destinations of the rolling-checksum reference
words and S_WSUM_REF) plus word 2; floats are the table positions that change when the weights change (three
deterministic perturbed weight sets against the built-in; every position must differ in at least one) minus the
integers. Both are cross-checked (integers are a subset of the varying positions; every float position is item
payload, never a header / count / range word).

The id-cache hazard: nam_full_floor.model_table(w) and nam_full2_floor.model_table(w) cache by id(w). A freed
weight list's id can be reused in one process and the cache then returns another capture's table. Every
conversion here clears both caches before and after the call and keeps the weights alive for its duration.
"""
import hashlib
import json
import math
import os
import struct
import sys
import zlib

RAW_PACKING_VERSION = 1
N_FLOATS, N_INTS, N_RUNS_V1 = 12075, 32, 73       # the pinned v1 sizes (asserted)
RAW_WORDS = N_FLOATS + N_INTS                     # 12,107
RAW_BYTES = 4 * RAW_WORDS                         # 48,428
TABLE_WORDS = 13495
CHANNELS = 8
N_WEIGHTS = 12146
M32 = 0xFFFFFFFF

HERE = os.path.dirname(os.path.abspath(__file__))
# the generator is this folder: nam_full2_floor, nam_full_floor, fn1_layout, a2_ref, nam_full_simd
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import a2_ref  # noqa: E402
import nam_full2_floor as K2  # noqa: E402
import nam_full_floor as K1  # noqa: E402
from fn1_layout import FN_BASE, LIMIT, LIMIT_V1, NL, S_WSUM_REF  # noqa: E402

SUM_WORD = K1.MODEL_HDR + K1.RNG_WORDS             # the last, unused range's hi (nam_full_floor.model_table)


class NamRawError(ValueError):
    """The input is not an A2 8-channel Full capture (or is unreadable / not finite float32)."""


def _clear_caches():
    K1._TABLES.clear()
    K2._TABLES.clear()


def _table(w=None):
    """The model table for weights w (None: the built-in weights, nam_full_floor.builtin_weights), with no id()-keyed
    cache hit possible."""
    _clear_caches()
    try:
        return K2.model_table(w)
    finally:
        _clear_caches()


# ---------------------------------------------------------------------------------------------------------------
# the value map (derived from the generator)

class ValueMap:
    def __init__(self, floats, ints, runs, roll_runs):
        self.floats = floats          # table positions of the float words, ascending
        self.ints = ints              # table positions of the integer words, ascending (starts with 2)
        self.runs = runs              # [(start, length)] maximal runs over floats + ints
        self.roll_runs = roll_runs    # [(sel, offset, count)] the rolling-checksum runs, checksum order


def _runs(positions):
    out = []
    for p in positions:
        if out and p == out[-1][0] + out[-1][1]:
            out[-1][1] += 1
        else:
            out.append([p, 1])
    return [tuple(r) for r in out]


def _walk(tab):
    """table position -> (sel, destination offset) for every copy-item payload word."""
    dst = {}
    i = K1.ITEMS_OFF
    while i < len(tab):
        h, n = tab[i], tab[i + 1]
        i += 2
        if h & K1.F_FILL:
            continue
        sel, o = (h >> 20) & 3, h & 0xFFFFF
        for q in range(n):
            dst[i + q] = (sel, o + q)
        i += n
    return dst


_VM = {}


def value_map():
    if "vm" in _VM:
        return _VM["vm"]
    import random
    src = _table()
    assert len(src) == TABLE_WORDS, len(src)
    _, _, runs_ck, _ = K1.init_image(K1.builtin_weights())
    n_ck = len(runs_ck)
    dst = _walk(src)
    wl = K1.W_LIST
    ints = {2}
    for p, (s, o) in dst.items():
        if s == K1.SEL_ABS and ((wl <= o < wl + 2 * n_ck and (o - wl) % 2 == 1) or o == FN_BASE + S_WSUM_REF):
            ints.add(p)
    w0 = list(K1.builtin_weights())
    rng = random.Random(7)
    keep, tabs = [], [src]
    for _ in range(3):
        wt = [x * (1 + .1 * rng.uniform(-1, 1)) + 1e-3 * rng.uniform(-1, 1) for x in w0]
        keep.append(wt)
        tabs.append(_table(wt))
    assert all(len(t) == TABLE_WORDS for t in tabs)
    var = [i for i in range(TABLE_WORDS) if len({t[i] for t in tabs}) > 1]
    assert ints <= set(var), "an integer position does not vary with the weights"
    floats = [i for i in var if i not in ints]
    assert all(i in dst for i in floats), "a float position is not copy-item payload"
    ints = sorted(ints)
    runs = _runs(var)
    assert (len(floats), len(ints), len(runs)) == (N_FLOATS, N_INTS, N_RUNS_V1), (len(floats), len(ints), len(runs))
    vm = ValueMap(floats, ints, runs, [(s, o, m) for s, o, m, _ in runs_ck])
    _VM["vm"] = vm
    return vm


def template():
    """The built-in table with every value word (float and integer) zeroed."""
    vm = value_map()
    t = _table()
    for i in vm.floats + vm.ints:
        t[i] = 0
    return t


def layout_id(table):
    """First 32 bits of SHA-1 over the table's words (LE u32) with every value word zeroed and the self-check's limit
    taken out (module docstring)."""
    vm = value_map()
    if len(table) != TABLE_WORDS:
        raise NamRawError(f"table has {len(table)} words, not {TABLE_WORDS}")
    t = list(table)
    for i in vm.floats + vm.ints + [SUM_WORD]:
        t[i] = 0
    for i, (sel, off) in _walk(t).items():
        if sel == K1.SEL_ABS and K1.W_DL <= off <= K1.W_DL + NL:
            t[i] = (t[i] - (LIMIT - LIMIT_V1)) & M32
    return int(hashlib.sha1(struct.pack("<%dI" % TABLE_WORDS, *t)).hexdigest()[:8], 16)


def vmap_id():
    """First 32 bits of SHA-1 over the value-map description (module docstring)."""
    vm = value_map()
    fr = _runs(sorted(vm.floats))
    s = [RAW_PACKING_VERSION, TABLE_WORDS, len(fr)]
    for a, n in fr:
        s += [a, n]
    s += [len(vm.ints)] + sorted(vm.ints)
    s += [len(vm.roll_runs)]
    for sel, off, m in vm.roll_runs:
        s += [sel, off, m]
    return int(hashlib.sha1(struct.pack("<%dI" % len(s), *s)).hexdigest()[:8], 16)


def merge(template_words, raw):
    """Scatter raw values v1 (bytes or a list of 12,107 words) into a copy of template_words (13,495 words: the
    zeroed template, or any table of the same layout). W[2] comes from the raw payload (end-to-end check)."""
    vm = value_map()
    if len(template_words) != TABLE_WORDS:
        raise NamRawError(f"template has {len(template_words)} words, not {TABLE_WORDS}")
    if isinstance(raw, (bytes, bytearray, memoryview)):
        if len(raw) != RAW_BYTES:
            raise NamRawError(f"raw payload is {len(raw)} bytes, not {RAW_BYTES}")
        vals = struct.unpack("<%dI" % RAW_WORDS, bytes(raw))
    else:
        vals = list(raw)
        if len(vals) != RAW_WORDS:
            raise NamRawError(f"raw payload is {len(vals)} words, not {RAW_WORDS}")
    out = list(template_words)
    for j, i in enumerate(vm.floats):
        out[i] = vals[j]
    for j, i in enumerate(vm.ints):
        out[i] = vals[N_FLOATS + j]
    return out


# ---------------------------------------------------------------------------------------------------------------
# the .nam

_LEAKY = {"type": "LeakyReLU", "negative_slope": 0.01}


def _a2_config_problem(m):
    """None if the WaveNet model dict m is the A2 8-channel architecture the Full kernel implements, else why not."""
    c = m.get("config")
    if not isinstance(c, dict) or not isinstance(c.get("layers"), list) or len(c["layers"]) != 1:
        return "not a one-layer-array WaveNet"
    L = c["layers"][0]
    n = len(a2_ref.KERNEL)

    def listed(key, want):
        v = L.get(key)
        return v == want if isinstance(v, list) else False
    checks = [
        (L.get("channels") == CHANNELS and L.get("bottleneck") == CHANNELS, "not 8 channels / bottleneck 8"),
        (L.get("input_size") == 1 and L.get("condition_size") == 1, "input / condition size not 1"),
        (listed("kernel_sizes", list(a2_ref.KERNEL)), "kernel sizes are not A2's"),
        (listed("dilations", list(a2_ref.DILATION)), "dilations are not A2's"),
        (listed("activation", [_LEAKY] * n), "activation is not LeakyReLU 0.01 on every layer"),
        (listed("gating_mode", ["none"] * n), "gated layers"),
        (listed("secondary_activation", [None] * n), "secondary activation"),
        ((L.get("head") or {}).get("kernel_size") == a2_ref.HEAD_TAPS and (L.get("head") or {}).get("bias") is True
         and (L.get("head") or {}).get("out_channels") == 1, "head is not the 16-tap biased 1-channel head"),
        ((L.get("head1x1") or {}).get("active") is False, "head 1x1 active"),
        ((L.get("layer1x1") or {}).get("active") is True and (L.get("layer1x1") or {}).get("groups") == 1,
         "layer 1x1 not active / grouped"),
        (L.get("groups_input") == 1 and L.get("groups_input_mixin") == 1, "grouped input"),
        (L.get("slimmable") is None, "slimmable layer"),
        (all((L.get(k) or {}).get("active") is False for k in L if k.endswith("_film")), "FiLM active"),
    ]
    for ok, why in checks:
        if not ok:
            return why
    return None


def _pick_submodel(d):
    """The model dict the generator would use (a2_ref.load: the first WaveNet whose first layer array has 8
    channels), or None."""
    subs = [s.get("model", {}) for s in d["config"]["submodels"]] if d.get("architecture") == "SlimmableContainer" else [d]
    for m in subs:
        try:
            if m.get("architecture") == "WaveNet" and m["config"]["layers"][0]["channels"] == CHANNELS:
                return m
        except (KeyError, IndexError, TypeError, AttributeError):
            continue
    return None


def _name_of(d, m, path):
    for src in (m, d):
        md = src.get("metadata") if isinstance(src, dict) else None
        if isinstance(md, dict) and isinstance(md.get("name"), str) and md["name"].strip():
            nm = md["name"].strip()
            break
    else:
        nm = os.path.splitext(os.path.basename(path))[0]
    b = nm.encode("utf-8")[:64]
    return b.decode("utf-8", "ignore")


def load_weights(nam_path):
    """(weights, cid, name) of the 8-channel A2 submodel of nam_path, or NamRawError."""
    try:
        with open(nam_path, "rb") as f:
            blob = f.read()
        d = json.loads(blob.decode("utf-8"))
    except (OSError, ValueError) as ex:      # UnicodeDecodeError and JSONDecodeError are ValueErrors
        raise NamRawError(f"{nam_path}: not a readable .nam file ({type(ex).__name__}: {ex})") from None
    if not isinstance(d, dict) or not isinstance(d.get("config"), dict):
        raise NamRawError(f"{nam_path}: no model config")
    m = _pick_submodel(d)
    if m is None:
        raise NamRawError(f"{nam_path}: no 8-channel WaveNet model")
    why = _a2_config_problem(m)
    if why:
        raise NamRawError(f"{nam_path}: not an A2 Full (8-channel) capture: {why}")
    w = m.get("weights")
    if not isinstance(w, list) or len(w) != N_WEIGHTS:
        raise NamRawError(f"{nam_path}: {len(w) if isinstance(w, list) else 'no'} weights, an A2 8-channel model "
                          f"has {N_WEIGHTS}")
    out = []
    for x in w:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            raise NamRawError(f"{nam_path}: a weight is not a finite number")
        try:
            struct.pack("<f", x)
        except OverflowError:
            raise NamRawError(f"{nam_path}: a weight does not fit float32") from None
        out.append(float(x))
    # the generator's own loader must pick the same list (same submodel)
    ref = a2_ref.load(nam_path, CHANNELS)
    if list(ref) != out:
        raise NamRawError(f"{nam_path}: submodel selection differs from the generator's loader")
    return ref, hashlib.sha256(blob).digest()[:16], _name_of(d, m, nam_path)


def to_raw_v1(nam_path):
    """Convert one .nam to (raw values v1 bytes, {layout, vmap, crc32, cid, name}); raises NamRawError."""
    vm = value_map()
    w, cid, name = load_weights(nam_path)
    t = _table(w)                       # caches cleared around the call; w stays alive here
    if len(t) != TABLE_WORDS:
        raise NamRawError(f"generator produced {len(t)} words, not {TABLE_WORDS}")
    vals = [t[i] for i in vm.floats] + [t[i] for i in vm.ints]
    raw = struct.pack("<%dI" % RAW_WORDS, *vals)
    # self-check: the merge into the zeroed template reproduces the table, structure words are the template's,
    # W[2] equals the sum of W[3..]
    tpl = template()
    m = merge(tpl, raw)
    if m != t:
        raise NamRawError("self-check failed: merge(template, values) != table")
    if (sum(m[3:]) & M32) != m[2]:
        raise NamRawError("self-check failed: W[2] != sum(W[3:])")
    info = dict(layout=layout_id(t), vmap=vmap_id(), crc32=zlib.crc32(raw) & M32, cid=cid, name=name)
    del w
    return raw, info

