"""The capture rules area: what lets the Floor pick a NAM capture's picture by itself (m4/capture_pick.s, design
docs/CAPTURE_PICK.md). Pure Python, no hardware.

`floor_look.py send` writes it with the capture set when the store input has `nam.rules` (the editor's picking rules,
icons.json's shape); `floor_look.py look` rewrites its guard sector. The firmware reads it once, at the first paint of a NAM
block, into CRB.

    build(packs, choices, guards)   -> the area's bytes (whole sectors, at most SIZE)
    guards_sector(guards)           -> sector 1 alone (a look rewrites only this one)
    name_hash(name)                 -> the slot name's hash, as the firmware makes it (a link's guard)
    pick(area, name)                -> the choice the firmware picks for a capture name (None: none)
    slot_picture(area, name, link, column) -> what the firmware shows for a slot (its link, or a pick)

pick / slot_picture are the firmware's algorithm step for step (tests/test_capture_pick.py runs both on the same names).
They agree with the editor's capture_icons.pick for a capture of unknown gear wherever a keyword matches; a name no keyword
matches gets a generic picture by its FNV-1a hash here, by its SHA-1 in the editor.

Area (SECTORS sectors at SECTOR; little-endian):
  +0     "HXCR", u16 format 1, u16 sectors in use, u16 P choices, u16 G generic choices, 4 zero bytes
  +512   u32 guard[128] by capture slot - 1: the hash of the name a slot's link was made for; 0 = the link always wins
  +1024  {u16 picture, u16 icon}[P] by choice (0xffff none), then u16 generic[G] (choices), then the rows, then a 0 byte
  row:   u8 size (even), u8 L, u8 flags (F_DIGIT, F_CUE), i8 score, i8 score with a cab cue, 0, u16 choice, L keyword bytes
"""
import hashlib
import json
import os
import struct

SECTOR = 0x45FFB0               # 64 sectors just below the manifest (floor_manifest.SECTOR 0x45fff0): 0x442800..0x45ffef is free
SECTORS = 64
SIZE = SECTORS * 512
MAGIC = b"HXCR"
FORMAT = 1
GUARDS = 512
CHOICES = 1024
MAX_CHOICES = 1024
MAX_GENERIC = 256
NAME_MAX = 63                   # the block title copies at most 63 bytes of a User IR name
RAM = 0x29908000                # m4/capture_pick.s CRB: the area's RAM copy
F_DIGIT, F_CUE = 1, 2
NONE = 0xFFFF
FNV_BASIS, FNV_PRIME = 0x811C9DC5, 0x01000193
# the editor's CAB_CUE (capture_icons.py): (?<![a-z0-9])(\dx\d\d?|cab|cabinet|ir|irs|impulse|speaker)(?![a-z]); "#x#" with a
# no-letter tail is \dx\d\d?(?![a-z]) (the regex backs off to \dx\d before a digit)
CAB_CUE = ("#x#", "cab", "cabinet", "ir", "irs", "impulse", "speaker")


class RulesError(ValueError):
    pass


# ---- names ---------------------------------------------------------------------------------------------------------------

def name_bytes(name):
    """A slot name as the Floor holds it: UTF-8, cut at a NUL and at NAME_MAX bytes."""
    raw = name.encode("utf-8") if isinstance(name, str) else bytes(name or b"")
    return raw.split(b"\0", 1)[0][:NAME_MAX]


def name_hash(name):
    """FNV-1a of the name's bytes (1 when that is 0); 0 for an empty name (m4/capture_pick.s cp_hash)."""
    raw = name_bytes(name)
    if not raw:
        return 0
    h = FNV_BASIS
    for c in raw:
        h = ((h ^ c) * FNV_PRIME) & 0xFFFFFFFF
    return h or 1


def _text(raw, camel):
    """m4/capture_pick.s cp_norm: a space, the name lowercased with every run of other characters than a-z 0-9 . + as one
    space (and with camel, a space before an uppercase letter that follows a lowercase one), a space."""
    out = bytearray(b" ")

    def space():
        if out[-1] != 0x20:
            out.append(0x20)
    low = False
    for c in raw:
        if 65 <= c <= 90:
            if low and camel:
                space()
            out.append(c + 32)
            low = False
        elif 97 <= c <= 122:
            out.append(c)
            low = True
        else:
            low = False
            if 48 <= c <= 57 or c in b".+":
                out.append(c)
            else:
                space()
    space()
    return bytes(out)


def texts(name):
    raw = name_bytes(name)
    return _text(raw, True), _text(raw, False)


def _alnum(c):
    return 97 <= c <= 122 or 48 <= c <= 57


def find(text, kw, digit_tail):
    """m4/capture_pick.s cp_find: kw in text, after a character that is not a-z 0-9, with its tail rule."""
    end, n = len(text) - 1, len(kw)
    for i in range(1, end - n + 1):
        if _alnum(text[i - 1]):
            continue
        if all((48 <= t <= 57) if k == 0x23 else k == t for k, t in zip(kw, text[i:i + n])):
            nxt = text[i + n]
            if 48 <= nxt <= 57:
                ok = not digit_tail
            elif 97 <= nxt <= 122:
                ok = bool(digit_tail)
            else:
                ok = True
            if ok:
                return True
    return False


# ---- the editor's rules -> rows ------------------------------------------------------------------------------------------

def keyword_text(keyword):
    """A keyword as the editor matches it (capture_icons._words(keyword).strip()), as bytes; None when nothing is left."""
    t = _text(keyword.encode("ascii", "replace").replace(b"?", b" "), True).strip()
    return t or None


def load_packs(value, base_dir=None):
    """The store input's nam.rules: one rules object (icons.json's shape), a path to one, or a list of them -> [object]."""
    items = value if isinstance(value, list) else [value]
    out = []
    for k, item in enumerate(items):
        if isinstance(item, str):
            path = item if os.path.isabs(item) or not base_dir else os.path.join(base_dir, item)
            try:
                with open(path, encoding="utf-8") as f:
                    item = json.load(f)
            except (OSError, ValueError) as e:
                raise RulesError(f"nam.rules[{k}]: {e}") from None
        if not isinstance(item, dict) or not isinstance(item.get("icons"), list):
            raise RulesError(f"nam.rules[{k}]: an object with \"icons\": [{{id, group, keywords}}] is expected")
        for icon in item["icons"]:
            if not isinstance(icon, dict) or not isinstance(icon.get("id"), str) \
                    or not all(isinstance(w, str) for w in icon.get("keywords") or []):
                raise RulesError(f"nam.rules[{k}]: each icon needs an id and a list of keywords")
        out.append(item)
    return out


def rows_of(packs, idents):
    """([(keyword bytes, flags, score, score with a cue, choice)], [generic choices], [ids skipped]) for the rules of packs
    against the pictures on the Floor (idents, in choice order). Rows: the cab cues first, then every keyword in the packs'
    order (the editor's order: icons, then keywords). Earlier packs win ties."""
    index = {ident: k for k, ident in enumerate(idents)}
    cues = (packs[0].get("cab_cue") if packs else None) or CAB_CUE
    rows = [(kw.encode("ascii"), 0, 0, 0, NONE) for kw in cues]
    rows = [(kw, F_CUE | (F_DIGIT if kw[-1:].isdigit() else 0), s0, s1, k) for kw, _, s0, s1, k in rows]
    skipped = []
    for pack in packs:
        weak = set(pack.get("weak") or [])
        for icon in pack["icons"]:
            k = index.get(icon["id"])
            if k is None:
                skipped.append(icon["id"])
                continue
            for keyword in icon.get("keywords") or []:
                kw = keyword_text(keyword)
                if not kw or len(kw) > 120:
                    continue
                score = 1 if keyword in weak else len(keyword)
                s0, s1 = (score - 3, score + 10) if icon.get("group") == "cab" else (score, score)
                flags = F_DIGIT if keyword[-1].isdigit() else 0
                rows.append((kw, flags, max(-128, min(127, s0)), max(-128, min(127, s1)), k))
    generic = []
    for pack in packs:
        g = pack.get("generic")
        pool = g if isinstance(g, list) else (g or {}).get("other") if isinstance(g, dict) else None
        if pool:
            generic = [index[i] for i in pool if i in index]
            if generic:
                break
    return rows, generic[:MAX_GENERIC], skipped


def build(packs, choices, guards=None):
    """The area's bytes (whole sectors). choices: [(ident, picture index or None, icon index or None)] in choice order;
    guards: {slot: name hash}."""
    if len(choices) > MAX_CHOICES:
        raise RulesError(f"{len(choices)} capture pictures: the Floor picks among at most {MAX_CHOICES}")
    rows, generic, _ = rows_of(packs, [c[0] for c in choices])
    body = bytearray()
    for pic, icon in ((c[1], c[2]) for c in choices):
        body += struct.pack("<HH", NONE if pic is None else pic, NONE if icon is None else icon)
    body += struct.pack(f"<{len(generic)}H", *generic)
    for kw, flags, s0, s1, k in rows:
        size = 8 + len(kw) + (len(kw) & 1)
        body += struct.pack("<BBBbbBH", size, len(kw), flags, s0, s1, 0, k) + kw + bytes(len(kw) & 1)
    body += b"\0\0"
    end = CHOICES + len(body)
    if end > SIZE:
        raise RulesError(f"the capture rules take {end} bytes: at most {SIZE} fit")
    sectors = (end + 511) // 512
    area = bytearray(sectors * 512)
    area[:16] = MAGIC + struct.pack("<HHHH", FORMAT, sectors, len(choices), len(generic)) + bytes(4)
    area[GUARDS:GUARDS + 512] = guards_sector(guards)
    area[CHOICES:end] = body
    return bytes(area)


def guards_sector(guards):
    g = [0] * 128
    for slot, h in (guards or {}).items():
        g[int(slot) - 1] = h & 0xFFFFFFFF
    return struct.pack("<128I", *g)


def guards_of(slots):
    """{slot: name hash} for the store input's nam slots that link a picture and name their capture."""
    return {int(s): name_hash(e["name"]) for s, e in slots.items()
            if e.get("name") and (e.get("picture") or e.get("icon") or e.get("ident")) and name_hash(e["name"])}


def summary(area, packs, idents):
    """The record's and the manifest's word on the area: {rows, choices, generic, sha} (sha: the rows and choices, not the
    guards, 12 hex digits)."""
    a = parse(area)
    rows, generic, skipped = rows_of(packs, idents)
    blob = bytearray(area)
    blob[GUARDS:GUARDS + 512] = bytes(512)
    return {"rows": len(a["rows"]), "keywords": len([r for r in rows if not r[1] & F_CUE]), "choices": a["P"],
            "generic": a["G"], "skipped": sorted(set(skipped)), "sha": hashlib.sha256(bytes(blob)).hexdigest()[:12]}


# ---- the firmware, in Python ---------------------------------------------------------------------------------------------

def parse(area):
    """The area as m4/capture_pick.s cr_load checks and reads it; None when the firmware would not use it."""
    area = bytes(area or b"")
    if len(area) < 16 or area[:4] != MAGIC:
        return None
    fmt, sectors, p, g = struct.unpack_from("<HHHH", area, 4)
    if fmt != FORMAT or sectors > SECTORS or p > MAX_CHOICES or g > MAX_GENERIC:
        return None
    area = area[:SIZE] + bytes(max(0, SIZE - len(area)))
    end = sectors * 512
    gen_at = CHOICES + 4 * p
    rows, at = [], gen_at + 2 * g
    while True:
        size = area[at]
        if size == 0 or at + size > end:
            break
        n = area[at + 1]
        if n + 8 > size:
            break
        if n:
            flags, s0, s1, _, k = struct.unpack_from("<BbbBH", area, at + 2)
            rows.append((area[at + 8:at + 8 + n], flags, s0, s1, k))
        at += size
    return {"P": p, "G": g, "sectors": sectors,
            "choices": [struct.unpack_from("<HH", area, CHOICES + 4 * k) for k in range(p)],
            "generic": list(struct.unpack_from(f"<{g}H", area, gen_at)), "rows": rows,
            "guards": list(struct.unpack_from("<128I", area, GUARDS))}


def pick(area, name):
    """m4/capture_pick.s cp_match: the choice for a capture name, None for none."""
    a = area if isinstance(area, dict) else parse(area)
    h = name_hash(name)
    if a is None or not h:
        return None
    t1, t2 = texts(name)
    cue, best, choice = False, -256, NONE
    for kw, flags, s0, s1, k in a["rows"]:
        if find(t1, kw, flags & F_DIGIT) or find(t2, kw, flags & F_DIGIT):
            if flags & F_CUE:
                cue = True
                continue
            s = s1 if cue else s0
            if s > best:
                best, choice = s, k
    if choice == NONE and a["G"]:
        choice = a["generic"][h % a["G"]]
    return None if choice == NONE else choice


def slot_picture(area, slot, name, link, column=0):
    """m4/capture_pick.s cp_pick: what a capture slot (1..128) shows, link being its slot table entry (0xffff none) and
    column 0 the Focus View picture, 1 the chain icon. 0xffff: none."""
    a = area if isinstance(area, dict) else parse(area)
    if a is None:
        return link
    h = name_hash(name)
    guard = a["guards"][slot - 1]
    if link != NONE and (guard == 0 or guard == h):
        return link
    if not h:
        return NONE
    k = pick(a, name)
    if k is None or k >= a["P"]:
        return NONE
    return a["choices"][k][column]
