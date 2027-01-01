"""stage_3band_fix.py in.l6ia out.l6ia | --check image: a fault of Line 6's in the stock 3-Band Comp (stereo), fixed.

The low band has two low-pass filters a side, all on the Lo X Freq knob. In the stereo model's blob one of the knob's links goes to the right
side's first filter (path 31), which has one already, instead of the left side's first (path 28). So that one stays at 1000 Hz: with Lo X Freq
anywhere below, the left low band has another slope and phase than the right. The mono model is right: the same link goes to its low band's
first filter.

The fix is one word of the blob (Entry 5): the link's path. Knobs, preset values and DSP cost stay. A preset with this block sounds a little
different on the left. The blob must be stock's, word for word, or the stage refuses it. docs/STOCK_3BAND.md"""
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

E_DB, E_GL = 4, 5
MODEL = "HD2_Compressor3BandCompStereo"
WORD, WRONG, RIGHT = 1324, 35, 173                       # the link's path: where in the blob the values [31] and [28] are
STOCK = "70541fcb5e9e1f4a444cc26f36c0efabe4f907d82c828a02ba1b9d79578441bd"     # sha256 of the blob, before and after
FIXED = "68fb7fa3569dec358a780d79f34675dac3d13c1a858f96ba4107d9b2a01e0ab4"


def place(data):
    """-> (Entry 5, the blob's first byte in it, its length in bytes)"""
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, E_DB))
    k = pa.find_model(db, MODEL)["blob_index"]
    assert [m["name"] for m in db["models"] if m["blob_index"] == k] == [MODEL], "another model shares the blob"
    e5 = pa.get_entry_swapped(data, E_GL)
    n, at = struct.unpack_from("<2I", e5, 4 * (struct.unpack_from("<I", e5, 12)[0] + 2 * k))      # the directory: length, offset
    return e5, 4 * at, 4 * n


def digest(e5, at, n):
    return hashlib.sha256(e5[at:at + n]).hexdigest()


def apply(data):
    """Entry 5 with the one word changed."""
    e5, at, n = place(data)
    assert digest(e5, at, n) == STOCK, f"{MODEL} is not stock's"
    w = at + 4 * WORD
    assert struct.unpack_from("<I", e5, w) == (WRONG,)
    new = e5[:w] + struct.pack("<I", RIGHT) + e5[w + 4:]
    assert digest(new, at, n) == FIXED and len(new) == len(e5)
    return new


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    data, _ = pa.load_l6ia_from_any(args[0])
    if "--check" in sys.argv:
        assert digest(*place(data)) == FIXED, f"{MODEL} is not the fixed one"
        print(f"3-Band Comp fix check: {os.path.basename(args[0])}: Lo X Freq reaches the left low band's first filter")
        return
    img, _, _ = l6ia.rebuild_archive(data, {E_GL: apply(data)})
    assert all(pa.get_entry_swapped(img, j) == pa.get_entry_swapped(data, j) for j in range(16) if j != E_GL), "another entry changed"
    with open(args[1], "wb") as f:
        f.write(img)
    print(f"3-Band Comp (stereo): Lo X Freq reaches the left low band's first filter (one word of its blob)\nwrote {args[1]}")


if __name__ == "__main__":
    main()
