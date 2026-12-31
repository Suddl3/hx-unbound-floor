"""stage_hdrive_fix.py in.l6ia out.l6ia | --check image: a fault of Line 6's in the stock Horizon Drive (stereo), fixed.

The block ends in a gate a side (paths 30 and 60). Gate Range picks one of two curves for it, Authentic or Extended. In the stereo model's blob the knob
is linked to the right side's gate only, so the left one stays on Authentic. The mono model and both Horizon Gates have the link on every side.

The fix is one link more in the blob's knob map (Entry 5): four words, and the offsets and counts that go with them. Knobs, preset values and DSP cost
stay. A preset with this block on Extended gates harder on the left. The blob must be stock's, word for word, or the stage refuses it.

The four words come off the end of the stock directory, which nothing reads once stage_model has made its own (stage_model.pin_blob0 does the same). So
only the blobs up to this one move, four words down; Blob 0, with NAM Full's table read from a fixed place on the eMMC, stays. Runs after
stage_kernel. docs/STOCK_HORIZON_DRIVE.md"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from upstream import TOOLS                               # noqa: E402
sys.path.insert(0, TOOLS)
import l6ia                                              # noqa: E402
import patch_amp as pa                                   # noqa: E402
import stage_model                                       # noqa: E402

E_DB, E_GL = 4, 5
MODEL = "HD2_DistHorizonDriveStereo"
AT, LINK = 2523, (73, 74, 0, 0)                          # the new link: from Gate Range (node 73) to the left gate's curve (node 74), its input 0
MOVED = (4, 7, 8, 10, 969, 971, 973, *range(4312, 4920, 2))   # the offsets of what lies behind it, and the map's length (word 7)
COUNTS = (978, 983)                                      # the map's number of links, twice
STOCK = "c349607f18fc9f1222840fb60d808492b34a1bdc0ba9e102eb5f2d7edd706c1d"     # sha256 of the blob, before and after
FIXED = "618c5ea475052100e6f05949dad1aec3ab5fd765dd155a9f0a4ba46643058933"


def words(b):
    return list(struct.unpack(f"<{len(b) // 4}I", b))


def digest(blob):
    return hashlib.sha256(struct.pack(f"<{len(blob)}I", *blob)).hexdigest()


def place(data):
    """-> (Entry 5's words, the blob's number, its first word, its length)"""
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, E_DB))
    k = pa.find_model(db, MODEL)["blob_index"]
    assert [m["name"] for m in db["models"] if m["blob_index"] == k] == [MODEL], "another model shares the blob"
    w = words(pa.get_entry_swapped(data, E_GL))
    n, at = w[w[3] + 2 * k: w[3] + 2 * k + 2]
    return w, k, at, n


def fix(blob):
    assert digest(blob) == STOCK, f"{MODEL} is not stock's"
    new = list(blob)
    for i in MOVED:
        new[i] += len(LINK)
    for i in COUNTS:
        new[i] += 1
    new[AT:AT] = LINK
    assert digest(new) == FIXED
    return new


def apply(data):
    """Entry 5 with the link, as long as before."""
    w, k, at, n = place(data)
    d, nb, more = w[3], w[2], len(LINK)
    blobs = [w[w[d + 2 * j + 1]: w[d + 2 * j + 1] + w[d + 2 * j]] for j in range(nb)]
    first = min(w[d + 2 * j + 1] for j in range(nb))     # up to here the stock directory
    e5 = struct.pack(f"<{len(w)}I", *w)
    assert any(a <= first - more and first <= b for a, b in stage_model.entry5_dead(e5)), "the stock directory is in use (run stage_model first)"
    assert at < d == w[4] - 2 * nb, "the directory is not right before Blob 0"
    out = w[:first - more] + w[first:at] + fix(blobs[k]) + w[at + n:]
    for j in range(nb):
        if w[d + 2 * j + 1] <= at:
            out[d + 2 * j + 1] -= more
    out[d + 2 * k] += more
    blobs[k] = fix(blobs[k])
    assert len(out) == len(w) and out[:6] == w[:6] and out[d + 2 * nb:] == w[d + 2 * nb:]
    assert blobs == [out[out[d + 2 * j + 1]: out[d + 2 * j + 1] + out[d + 2 * j]] for j in range(nb)], "a blob changed"
    return struct.pack(f"<{len(out)}I", *out)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    data, _ = pa.load_l6ia_from_any(args[0])
    if "--check" in sys.argv:
        w, _, at, n = place(data)
        assert digest(w[at:at + n]) == FIXED, f"{MODEL} is not the fixed one"
        print(f"Horizon Drive fix check: {os.path.basename(args[0])}: Gate Range reaches both sides' gates")
        return
    img, _, _ = l6ia.rebuild_archive(data, {E_GL: apply(data)})
    assert all(pa.get_entry_swapped(img, j) == pa.get_entry_swapped(data, j) for j in range(16) if j != E_GL), "another entry changed"
    with open(args[1], "wb") as f:
        f.write(img)
    print(f"Horizon Drive (stereo): Gate Range reaches the left side's gate too (one link more in its blob)\nwrote {args[1]}")


if __name__ == "__main__":
    main()
