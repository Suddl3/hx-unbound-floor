#!/usr/bin/env python3
"""The list of the Floor's Global Settings (docs/settings_list.json, shown in docs/GLOBAL_SETTINGS.md). Files only: no
Floor, nothing sent anywhere.

  settings_list.py check                      the list against itself, against floor/settings.py and against the tables
                                              in GLOBAL_SETTINGS.md (no firmware needed)
  settings_list.py doc                        rewrite the tables in GLOBAL_SETTINGS.md from the JSON
  settings_list.py stock STOCK.hxf [--update] the facts that come from stock 3.80.0 (label, type, range, default, the
                                              words for each value, the menu page and knob) against the stock code, run in
                                              unicorn; --update rewrites them

The other fields of a row (`hx_edit`, `pc`, `why`, `note`, `known`) are kept by hand. tests/test_settings_list.py runs
check, and stock when HX_FLOOR_HXF is set.
"""
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.join(HERE, "..", "docs")
LIST = os.path.join(DOCS, "settings_list.json")
DOC = os.path.join(DOCS, "GLOBAL_SETTINGS.md")
sys.path.insert(0, HERE)
import firmware_map as fm  # noqa: E402

MAIN = range(137)
LIMITS, VALUE_TEXT = 0x2814EA2C, 0x280941C0
LABELS, LABEL_SIZE = 0x28097C58, 27
TYPES = {0: "none", 1: "bool", 2: "int", 3: "float"}
PC = {"ok": "yes", "ask": "ask first", "later": "later", "no": "no"}
# the menu's page tables: u16 IDs, six a page, 382 = no setting there; the page counts are six words at COUNTS
EMPTY, COUNTS = 382, 0x280C3E74
PAGES = (("Ins/Outs", 0x280C3E2C), ("Preferences", 0x280C3E8C), ("MIDI/Tempo", 0x280C3E5C),
         ("Footswitches", 0x280C3E20), ("EXP Pedals", 0x280C3E14), ("Displays", 0x280C3E08))
STOCK_FIELDS = ("label", "type", "min", "max", "default", "words", "page", "knob")


def load(path=LIST):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(m, path=LIST):
    rows = ",\n".join("  " + json.dumps(r, ensure_ascii=False) for r in m["settings"])
    head = json.dumps({k: v for k, v in m.items() if k != "settings"}, ensure_ascii=False, indent=1)[:-2]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(head + ',\n "settings": [\n' + rows + "\n ]\n}\n")


# ---- the stock code, run in unicorn ----

class StockCode:
    """Stock Entry 0 in unicorn: the limits function and the value-text function, which need no boot."""
    STACK, BUF, DONE = 0x20080000, 0x20090000, 0x20098000
    # reached by the two functions, and not part of the answer: the settings lock and two state reads
    RETURNS = {0x28109A84: 0xFFFFFFFD, 0x281567E0: 0, 0x281569F8: 0}

    def __init__(self, hxf):
        import unicorn as uc
        from unicorn import arm_const as a
        self.uc, self.a = uc, a
        e0, segs = fm.stock_entry0(hxf)
        self.u = u = uc.Uc(uc.UC_ARCH_ARM, uc.UC_MODE_THUMB | uc.UC_MODE_MCLASS)
        pages = set()
        for va, n in [(d, l) for d, l, _ in segs] + [(0x20000000, 0x100000), (0x28156000, 0x800000), (0x50000000, 0x10000)]:
            pages.update(range(va & ~0xFFF, va + n, 0x1000))
        for p in sorted(pages):
            u.mem_map(p, 0x1000)
        for d, l, f in segs:
            u.mem_write(d, bytes(e0[f:f + l]))
        for at in self.RETURNS:
            u.hook_add(uc.UC_HOOK_CODE, self._return, begin=at, end=at + 1)

    def _return(self, u, at, size, _):
        u.reg_write(self.a.UC_ARM_REG_R0, self.RETURNS[at])
        u.reg_write(self.a.UC_ARM_REG_PC, u.reg_read(self.a.UC_ARM_REG_LR))

    def call(self, fn, *args):
        a, u = self.a, self.u
        for r, v in zip((a.UC_ARM_REG_R0, a.UC_ARM_REG_R1, a.UC_ARM_REG_R2, a.UC_ARM_REG_R3), args):
            u.reg_write(r, v)
        u.reg_write(a.UC_ARM_REG_SP, self.STACK)
        u.reg_write(a.UC_ARM_REG_LR, self.DONE | 1)
        u.emu_start(fn | 1, self.DONE, count=100000)
        assert u.reg_read(a.UC_ARM_REG_PC) == self.DONE, f"{fn:#x} did not return"

    def string(self, at, n):
        return bytes(self.u.mem_read(at, n)).split(b"\0")[0].decode("latin1")

    def limits(self, sid):
        """(type, min, max, default) as the stock limits function gives them. The default is the one at +0x24, which the
        stock reset routine (0x28150930) writes. The value at +0xc is what a record starts with at boot; the two differ
        for one setting only, Auto Impedance (127)."""
        self.u.mem_write(self.BUF, struct.pack("<II", 0, sid) + bytes(0x20))
        self.call(LIMITS, self.BUF)
        r = bytes(self.u.mem_read(self.BUF, 0x28))
        t = r[8]
        val = [struct.unpack_from("<f" if t == 3 else "<i", r, o)[0] for o in (0x14, 0x1C, 0x24)]
        return (TYPES[t],) + tuple(round(v, 4) if t == 3 else v for v in val)

    def text(self, sid, t, value):
        out = self.BUF + 0x100
        self.u.mem_write(self.BUF, struct.pack("<Ii", t, value))
        self.u.mem_write(out, bytes(64))
        try:
            self.call(VALUE_TEXT, sid, self.BUF, out, 32)
        except self.uc.UcError:          # the Variax model names come from a list that is not in the main program
            return None
        return self.string(out, 32)

    def places(self):
        """{ID: (page, knob)} from the menu's page tables."""
        got = {}
        counts = struct.unpack("<6I", bytes(self.u.mem_read(COUNTS, 24)))
        for (name, at), n in zip(PAGES, counts):
            ids = struct.unpack(f"<{6 * n}H", bytes(self.u.mem_read(at, 12 * n)))
            for i, sid in enumerate(ids):
                if sid != EMPTY:
                    assert sid not in got, sid
                    got[sid] = (f"{name} {i // 6 + 1}", i % 6 + 1)
        return got

    def row(self, sid, places):
        """The stock fields of one main-table setting."""
        t, lo, hi, default = self.limits(sid)
        label = self.string(LABELS + LABEL_SIZE * sid, LABEL_SIZE)
        r = {"label": " ".join(label.split()).replace("/ ", "/"), "type": t, "min": lo, "max": hi, "default": default}
        # an ID without a label has no words of its own: the stock code answers with whatever its last case prints
        if r["label"] and t in ("bool", "int") and hi - lo <= 20:
            words = [self.text(sid, 1 if t == "bool" else 2, v) for v in range(lo, hi + 1)]
            if all(words):
                r["words"] = words
        if sid in places:
            r["page"], r["knob"] = places[sid]
        return r


def stock_problems(m, hxf, update=False):
    code, bad = StockCode(hxf), []
    places = code.places()
    by_id = {r["id"]: r for r in m["settings"]}
    for sid in MAIN:
        want, have = code.row(sid, places), by_id[sid]
        for k in STOCK_FIELDS:
            if have.get(k) != want.get(k):
                bad.append(f"ID {sid} {k}: the list says {have.get(k)!r}, stock {want.get(k)!r}")
                if update:
                    have.pop(k, None)
                    if k in want:
                        have[k] = want[k]
    for sid, (page, knob) in places.items():
        have = by_id[sid]
        if (have.get("page"), have.get("knob")) != (page, knob):
            bad.append(f"ID {sid}: the list puts it at {have.get('page')} knob {have.get('knob')}, stock {page} knob {knob}")
            if update:
                have["page"], have["knob"] = page, knob
    return bad


# ---- without firmware ----

def as_built(r):
    """The row as an Unbound build has it: the fields under "ours" in place of the stock ones."""
    return {**r, **(r.get("ours") or {})}


def problems(m):
    sys.path.insert(0, fm.FLOOR)
    import settings as S
    freed = {p.legacy: p.key for p in S.REGISTRY if p.legacy}
    bad, seen = [], set()
    for r in m["settings"]:
        sid = r["id"]
        if sid in seen:
            bad.append(f"ID {sid} twice")
        seen.add(sid)
        if r.get("pc") not in PC:
            bad.append(f"ID {sid}: pc is {r.get('pc')!r}, not one of {', '.join(PC)}")
        if r["pc"] != "ok" and not r.get("why"):
            bad.append(f"ID {sid}: no reason given")
        if not r.get("known"):
            bad.append(f"ID {sid}: does not say how it is known")
        if "words" in r and len(r["words"]) != r["max"] - r["min"] + 1:
            bad.append(f"ID {sid}: {len(r['words'])} words for {r['min']}..{r['max']}")
        if None not in (r.get("min"), r.get("max"), r.get("default")) and not r["min"] <= r["default"] <= r["max"]:
            bad.append(f"ID {sid}: the default is out of range")
        if sid in S.IDS and (r.get("ours") or {}).get("key") != S.IDS[sid]:
            bad.append(f"ID {sid}: settings.py claims it as {S.IDS[sid]}, the list says {(r.get('ours') or {}).get('key')}")
        if r.get("ours") and sid not in S.IDS:
            bad.append(f"ID {sid}: the list calls it ours, settings.py does not claim it")
        if r.get("ours"):
            b = as_built(r)
            if "words" in b and len(b["words"]) != b["max"] - b["min"] + 1:
                bad.append(f"ID {sid}: {len(b['words'])} words for our {b['min']}..{b['max']}")
            if isinstance(b["default"], int) and not b["min"] <= b["default"] <= b["max"]:
                bad.append(f"ID {sid}: our default is out of our range")
        if sid in S.SHIPPED_IDS and (r.get("ours") or r.get("freed") != freed.get(sid)):
            bad.append(f"ID {sid}: settings were stored here before the packs ({freed.get(sid)}): mark it freed, not ours")
        if sid in S.POOL and sid not in S.IDS and sid not in S.SHIPPED_IDS and not r.get("spare"):
            bad.append(f"ID {sid}: spare in settings.py, not marked in the list")
    missing = [i for i in MAIN if i not in seen]
    if missing:
        bad.append(f"not in the list: {missing}")
    if "ours" not in str(m["settings"]):
        bad.append("none of our settings is in the list")
    return bad


# ---- the document's tables ----

def num(v):
    return "?" if v is None else f"{v:g}"


def values(r):
    if (r.get("ours") or {}).get("text"):
        return r["ours"]["text"]
    w = (r.get("ours") or {}).get("words") or r.get("words")
    if r["id"] == 32:
        return "0 = 0 dB, then 1 to 18 = 9 to 60 dB in steps of 3"
    if r["id"] == 9:
        return "0 to 15 = channel 1 to 16, 16 = Omni"
    if w:
        return ", ".join(f"{i + r.get('min', 0)} = {x}" for i, x in enumerate(w))
    if r.get("seen"):
        return r["seen"]
    if r.get("type") == "none":
        return "no value"
    if r.get("min") is None:
        return "not known"
    return f"{num(r['min'])} to {num(r['max'])}" + (f" {r['unit']}" if r.get("unit") else "")


def default(r):
    o = r.get("ours") or {}
    d = o["default"] if "default" in o else r.get("default")
    return d if isinstance(d, str) else num(d)


def name(r):
    got = (r.get("ours") or {}).get("label") or r.get("label")
    return got or (f"({r['hx_edit']})" if r.get("hx_edit") else "(no name)")


def table(rows, cols):
    heads = {"id": "ID", "name": "Name", "hx": "HX Edit's name", "values": "Values", "default": "Default",
             "knob": "Knob", "pc": "From a PC", "why": "Why", "known": "Known from", "type": "Type"}
    get = {"id": lambda r: str(r["id"]), "name": name, "hx": lambda r: f"`{r['hx_edit']}`" if r.get("hx_edit") else "none",
           "values": values, "default": default, "knob": lambda r: str(r["knob"]), "pc": lambda r: PC[r["pc"]],
           "why": lambda r: r.get("why", ""), "known": lambda r: ", ".join(r["known"]), "type": lambda r: r.get("type", "?")}
    out = ["| " + " | ".join(heads[c] for c in cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(get[c](r).replace("|", "\\|") for c in cols) + " |" for r in rows]
    return "\n".join(out)


def blocks(m):
    rows = m["settings"]
    menu = []
    for cat, _ in PAGES:
        here = [r for r in rows if r.get("page", "").rsplit(" ", 1)[0] == cat]
        for page in sorted({r["page"] for r in here}):
            on = sorted((r for r in here if r["page"] == page), key=lambda r: r["knob"])
            menu += [f"**{cat}, page {page.rsplit(' ', 1)[1]}**", "",
                     table(on, ("knob", "id", "name", "values", "default", "pc", "why", "known")), ""]
    group = lambda g: [r for r in rows if r.get("group") == g]
    return {
        "menu": "\n".join(menu).rstrip(),
        "ours": table([r for r in rows if r.get("ours")], ("id", "name", "values", "default", "pc", "why", "hx")),
        "off-menu": table([r for r in rows if r["id"] in MAIN and not r.get("page") and not r.get("ours") and not r.get("spare")
                                and not r.get("freed")],
                          ("id", "name", "hx", "type", "values", "default", "pc", "why", "known")),
        "spare": table([r for r in rows if r.get("spare")], ("id", "hx", "type", "values", "default", "known")),
        "dsp-off-menu": table([r for r in group("dsp") if not r.get("page")], ("id", "name", "hx", "values", "default", "why", "known")),
        "eq": table(group("eq"), ("id", "name", "values", "default", "known")),
        "l6link": table(group("l6link"), ("id", "name")),
    }


def render(m, text):
    for k, body in blocks(m).items():
        pat = re.compile(rf"(<!-- list:{k} -->\n).*?(<!-- /list:{k} -->)", re.S)
        assert pat.search(text), f"GLOBAL_SETTINGS.md has no place for the table {k!r}"
        text = pat.sub(lambda x: x.group(1) + body + "\n" + x.group(2), text)
    return text


def doc_problems(m):
    with open(DOC, encoding="utf-8") as f:
        text = f.read()
    return [] if render(m, text) == text else ["GLOBAL_SETTINGS.md's tables are not what settings_list.json says: "
                                               "run settings_list.py doc"]


def main(argv):
    if not argv or argv[0] not in ("check", "doc", "stock") or (argv[0] == "stock" and len(argv) < 2):
        print(__doc__)
        return 2
    m = load()
    if argv[0] == "check":
        bad = problems(m) + doc_problems(m)
    elif argv[0] == "doc":
        with open(DOC, encoding="utf-8") as f:
            text = f.read()
        with open(DOC, "w", encoding="utf-8", newline="\n") as f:
            f.write(render(m, text))
        bad = []
    else:
        update = "--update" in argv
        bad = stock_problems(m, argv[1], update)
        if update:
            save(m)
            print("\n".join(bad) or "nothing to change")
            return 0
    print("\n".join(bad) if bad else f"{argv[0]}: OK ({len(m['settings'])} settings)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
