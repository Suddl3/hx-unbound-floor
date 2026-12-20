#!/usr/bin/env python3
"""NAM_FULL_NOTE=1 (off by default, not in the builder): "Used by NAM Full" on path 2's row of Look A's home view while
the engine lock holds (builds with NAM Full and Look A only).

Look A's parts for it are its "note" variant (look_panel.c built with -DFULL_NOTE; look_panel.py --note, or nam_note
with NAM_AMP_LIST=1), which stage_look.py takes. Its far part has one word, note_locked, 0 as built: this stage writes
the engine lock's LOCKED routine's address there (fullnam_lock.py, the build's LOCK.locked: read only, static words; it
returns path 1's NAM position while locked, else 0). With the word 0 nothing is ever drawn.

  python full_note.py --l6ia IN.l6ia OUT.l6ia LOCKED_HEX
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FAR_AT = 0x29F90000


def manifests():
    """{far MD5 as built: (tag, places)} of the note variants."""
    out = {}
    for tag in ("note", "nam_note", "nam_note_violet", "note_browse", "nam_note_browse", "nam_note_violet_browse"):
        path = os.path.join(HERE, "m4", f"look_a_{tag}.json")
        if tag.endswith("_browse") and not os.path.exists(path):
            continue
        with open(path, encoding="utf-8") as fh:
            man = json.load(fh)
        out[man["parts"]["far"]["md5"]] = (tag, {k: int(v, 16) for k, v in man["places"].items()})
    return out


def apply_e0(e0, locked):
    """Entry 0 (with Look A's note variant) -> (Entry 0 with note_locked = locked, log). Only that word changes."""
    import amp_list as al
    import stage_main as sm
    im = sm.Image(e0)
    blob = al.look_blob(im)
    assert blob, "full note: no Look A in this image"
    far = [(a, w, q) for a, w, q in blob[1] if a == FAR_AT]
    assert len(far) == 1
    _, wn, q = far[0]
    got = hashlib.md5(im.b[q:q + 4 * wn]).hexdigest()
    known = manifests()
    assert got in known, f"full note: Look A's far part is not a note variant ({got}): NAM_FULL_NOTE=1 needs Look A (L)"
    tag, places = known[got]
    at = places["note_locked"]
    o = q + at - FAR_AT
    assert im.b[o:o + 4] == bytes(4)
    assert 0x10000000 <= locked < 0x10100000, f"full note: LOCKED {locked:#x} is not in local SRAM"
    out = bytearray(e0)
    # the blob is in segment 2's bytes: the same offset in Entry 0
    out[o:o + 4] = struct.pack("<I", locked | 1)
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    import l6ia
    out = l6ia.fix_internal_crcs(bytes(out))
    return out, (tag, at), [f"NAM Full note: Look A's {tag} far part, note_locked ({at:#x}) -> LOCKED {locked:#x}"]


def verify_e0(new, old, at):
    """Every changed byte of Entry 0's segments is the note_locked word (in the blob's copy of the far part)."""
    import stage_main as sm
    a, b = sm.Image(new), sm.Image(old)
    assert [s[2] for s in a.segs] == [s[2] for s in b.segs]
    _, p2, _, d2, _ = b.segs[2]
    import amp_list as al
    q = [q for x, _, q in al.look_blob(b)[1] if x == FAR_AT][0]
    word = d2 + q - p2 + at - FAR_AT
    changed = 0
    for (_, p, l, d, _), (_, q2, _, _, _) in zip(b.segs, a.segs):
        for i in range(l):
            if a.b[q2 + i] != b.b[p + i]:
                assert word <= d + i < word + 4, f"full note: {d + i:#x} changed"
                changed += 1
    assert 1 <= changed <= 4
    return f"full note read back: {changed} bytes changed, all in note_locked"


def apply_l6ia(src, dst, locked):
    import stage_main as sm
    from upstream import TOOLS
    sys.path.insert(0, TOOLS)
    pa, l6ia = sm.pa, sm.l6ia
    data, _ = pa.load_l6ia_from_any(src)
    e0 = pa.get_entry_swapped(data, 0)
    new, (_, at), log = apply_e0(e0, locked)
    log.append(verify_e0(new, e0, at))
    img, _, _ = l6ia.rebuild_archive(data, {0: new})
    assert pa.get_entry_swapped(img, 0) == new
    for k in range(1, len(l6ia.parse(data))):
        assert pa.get_entry_swapped(img, k) == pa.get_entry_swapped(data, k), f"full note: Entry {k} changed"
    with open(dst, "wb") as fh:
        fh.write(img)
    return log


if __name__ == "__main__":
    if sys.argv[1:2] == ["--l6ia"] and len(sys.argv) == 5:
        print("\n".join(apply_l6ia(sys.argv[2], sys.argv[3], int(sys.argv[4], 16))))
    else:
        sys.exit(__doc__)
