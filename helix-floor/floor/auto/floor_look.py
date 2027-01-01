"""Send every picture to the Floor once, then change its look in seconds: the tool behind HX Edit Unbound's "Send to Floor".

  floor_look.py send --input store.json --record FILE [--look-a | --no-look-a] [--full] [--pace DUTY] [--json]
        the whole store in one go: every gear picture once, see-through (bit 15, docs/PICTURE_STORE.md "See-through gear"),
        so one picture sits on any background; every background in the scenes folder; every NAM capture picture of the
        capture set (nam.set) and each slot's own picture, as Focus View pictures and chain icons; the chain icons; the
        per-preset scene table (all 1016 entries, so any preset can get its own scene later). The old store's headers are cleared
        first and the new ones written last, so a half-written store is never read. Every piece is checked in the Floor's
        RAM before it goes to the eMMC; at the end the headers and a sector of every picture and background written are
        read back.
        What the Floor has already is left out (docs/PICTURE_STORE.md "Picture index"): only what the index on the Floor
        itself names, and after a sector of each was read back and is the same. Anything in doubt: everything is sent.
        --full: everything, whatever is there. The start and done lines say it: skipped (bytes), skipped_units (pictures,
        backgrounds, icons), full (null, "asked", "not-known": no index that counts, "changed": the card holds something
        else than the index says); done also sent (bytes). done and total count only what is really sent.
        Stopped (Cancel: the file RECORD.cancel, checked between pieces; or a lost USB link), the same command goes on where
        it stopped (RECORD.partial and the Floor's own mark say where). Done: RECORD says what is on the Floor.
        A restart of the Floor shows the new store (the firmware reads the headers once).
  floor_look.py look --input store.json --record FILE [--pace DUTY] [--json]
        the look only: which background each kind of block (set A), the theme pack (set B), set A or B (backgrounds.mode)
        and each stored preset ("stored") shows, and which capture picture each NAM capture slot shows (nam.slots: the
        slot tables of the picture and icon stores; only the slots listed change, null takes a slot's picture off: no
        picture, the stock frame). Written to the eMMC headers (a few sectors) and, when Focus View and
        the chain icons have read the stores already, into their RAM copies, so the Floor changes at the next paint: no
        restart, no firmware change. A changed slot table also rewrites the manifest's slots and RECORD.
        Every look (and every live change) also leaves no picture at the NAM blocks' preset ids
        (floor_emmc_art.NAM_PIDS) in the maps (set A, set B, the icon store's) and no icon slot pointing at a picture the
        icon map had there, on the eMMC and in the RAM copies, as a send writes them: a NAM block shows its capture's
        picture. On a store sent with pictures there, that changes the pictures hash: RECORD and the manifest take the
        new one.
        A scene that is not on the Floor yet: nothing is written, exit 3 (send again), with `missing`. A capture picture
        that is not: that slot keeps what it shows, the rest of the look goes on, and the look event says
        `missing_captures` (send again for those).
        The capture slots' kinds (nam.kinds, the NAM list's tabs) are read by the Floor once a start; after they are
        written, "list_ram" (the events "done", "look" and "saved") says whether it has read them again (floor_list.py):
        "live" (just now), "same" (it has them), "next-open" (on the home screen), "waits" (in use: ask live "list"), "restart".
  floor_look.py live --input store.json --record FILE [--once] [--json]
        the live look, through HX Edit Unbound's link bridge (hx-edit-unbound docs/LIVE_LOOK.md): reads the Floor's look
        once (one peek window: the eMMC headers, Focus View's RAM copies, the chain icons'), then takes
        lines on stdin, {"do": "look"} (the file's look as it is now), "save", "list" (the NAM list waits for its kinds: it
        is asked again until it takes them, event "list"), "forget" (read the Floor again), "quit".
        A look goes to the RAM copies at once (a few poke requests: event "live") and to the eMMC a moment later, several
        quick looks in one save (write_many: two peek windows; event "saved"). The link is held only for each read,
        change and save. A pipe that goes away ends it ("gone"). --once: read, one look, save, end. Events: "state", "live" (ram, writes, bytes, requests, ms, saving, missing_captures), "saved" (emmc, manifest,
        late, list_ram, saving and waiting: a newer look asked during the save that still waits for its own), "error" (why
        "stale": the Floor restarted since it was read; it is read again), "gone".
        --paint layer|all: a paint asked after each change that wrote RAM (a RAM write alone never repaints the screen;
        PAINT_STUB above; "live" says "painted"). Default off. --hold SECONDS: the bridge stream kept that long after a
        change (default LIVE_HOLD, 2 s), so a quick next change needs no new stream; let go before any read, save or end.
  floor_look.py paint --paint layer|all [--json]
        one paint asked and nothing else, by the link HX_LINK names: the first try of --paint on a Floor.
  floor_look.py plan --input store.json [--look-a | --no-look-a] [--json]
        what a send would write (pieces, MB, pictures, backgrounds), without a Floor.
  floor_look.py scenes [--record FILE] [--json]
        read only: each preset's own background in the scene table on the card (eMMC) and in Focus View's RAM copy (what
        the screen shows), two peek windows, nothing written. Look sync's check that a preset's look not saved in HX Edit
        (a draft) is on the screen and not on the card. With RECORD the scenes are named. The block looks too ("blocks":
        card, ram, differ), from the block table (block_look.py; its RAM copy only on a firmware that has it).
  floor_look.py status [--record FILE] [--backfill] [--full] [--presets OUT.json] [--json]
        what the Floor holds: its manifest (what the last finished send put there: auto/floor_manifest.py), the picture
        store, icons, scene table, whether they are the ones RECORD says were sent, and what the firmware says of itself.
        Fast, for HX Edit Unbound's every start: a firmware with the identify query (unbound_info.py, editor command 0x4f
        with the "mf" key) answers in one request; otherwise the eMMC is read through the poke with one peek window (a few
        seconds; no developer file needed). --full: always the eMMC, and Focus View's RAM copy too, in the same window.
        --presets: also what floor_presets.py says of the stored presets, into OUT.json, in the same window (one of its own
        where status needs none). Without an answer there is no OUT.json, and the line says why; status is as without it.
        --backfill: a Floor with pictures but no manifest (sent before manifests) gets one, from RECORD when its
        pictures_sha is the store's, else from the store's header alone (an eMMC write of 8 sectors; needs the developer file).

The RAM it writes: the store header's look bytes at 0x29900000 (m4/focus_emmc.s HDR: the background slots and mode, the
capture slot table at +1792, the maps' entries at the NAM ids), the scene table at 0x29902000 (STB), the icon store's
capture slot table and map entries at the NAM ids at 0x29A00000 + 1920 / + 144 (m4/focus_emmc.s TBL), plus
floor_emmc.py's buffer (0x29F20000..0x29F60000, below Look A at 0x29F60000). Look A's own change to the RAM
header (its 248 background rows, look_boot.c background()) is never written over.
Per-block looks (CONTRACT 7, store_input assign.blocks): the block table, 6 sectors at 0x45fff8 (block_look.BL_SEC) and its
RAM copy at 0x29902400 (block_look.BLT). Written only on a firmware that has it: its RAM copy holds "HXBL" (the firmware
puts an empty one there when Focus View first draws), or, before that, the identify query has "blk" in feat. RAM at
0x29902400 is never written unless it already holds "HXBL". A file without assign.blocks leaves the table as it is.
Not there yet (Focus View has drawn no block since the Floor started; the header's copy may be read already): a look whose
block looks are not the card's says blocks "next-open", and live reads RAM again (one peek window, at most every
BLT_RECHECK s) on the next change and while idle; once "HXBL" is there the last look goes there whole, a draft included.
A save's catch-up checks the table on its own as well.
A send's last step writes the manifest (8 sectors at 0x45fff0, cleared first with the headers).

The link (hx/hx_link.py): HX_LINK=usb is the Floor's own USB link, which HX Edit must not hold (close it first);
HX_LINK=pipe is HX Edit Unbound's link bridge, through HX Edit while it runs (a Floor firmware with the bridge port,
NAM_BRIDGE_PORT=1); unset or auto: the bridge when its pipe is there, else USB. The bridge's own errors have the why
"no-bridge-port" (this Floor's firmware has no bridge port), "bridge-busy" (another program has the bridge) and
"bridge-gone" (the bridge closed: HX Edit closed; or HX_LINK=pipe and no bridge). A send stopped by one goes on where it
stopped, by either link.
--pace DUTY (0 < DUTY <= 1): after each write request, a pause of took * (1 - DUTY) / DUTY, so HX Edit's own requests
get the Floor's one command queue between ours. Default: HX_LINK_PACE, else 0.5 through the bridge and 1 (no pause) on
USB. Reads (the peek windows) are not paced. send's start and done lines say "pace"; done also "paused" (seconds).
Exit codes: 0 done, 1 error, 2 cancelled, 3 a scene is not on the Floor, 4 the Floor's store is not the recorded one.
--json: one JSON object a line on stdout ({"event": "progress" | "done" | "look" | "status" | "cancelled" | "error", ...}),
each with "link": "bridge" or "usb" (the link this run uses) once the command is known.
"""
import concurrent.futures
import hashlib
import json
import os
import random
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FLOOR = os.environ.get("NAM_FLOOR_DIR", os.path.dirname(HERE))
sys.path.insert(0, FLOOR)
import floor_emmc_art as fea  # noqa: E402
import floor_check  # noqa: E402
import floor_unpack  # noqa: E402
import floor_list  # noqa: E402
import floor_refresh  # noqa: E402
import floor_info  # noqa: E402
import drawn  # noqa: E402
import floor_index  # noqa: E402
import floor_manifest as fm  # noqa: E402
import floor_presets  # noqa: E402
import store_input  # noqa: E402
import block_look  # noqa: E402
import hx_link  # noqa: E402  (auto/hx: floor_poke puts it on the path)

FORMAT = 1
HDR = 0x29900000                # m4/focus_emmc.s HDR: the RAM copy of the store header (read once, at the first paint)
STB = 0x29902000                # m4/focus_emmc.s STB: the RAM copy of the scene table
BG_SLOTS = 2072                 # header: set A's u8 slot[preset id] (bg_store.section: BG_HDR + 24)
BG_MODE = 2064                  # header: u16 mode, 0 set A, 1 set B
LOOK_A_ROWS_AT = 2062           # header: u16 rows (Look A changes the RAM copy to 248): never written by this tool
FULL_N = 1016                   # the scene table's entries (bg_store.STORED_MAX)
PICTURES_END = 2048             # header bytes before the background section: pictures, maps and NAM table (a send changes them)
SLOTS = 1792                    # header: u16 picture[128] by capture slot (floor_manifest.SLOTS_AT); +1784 the NAM marker + 1
ICON_RAM = 0x29A00000           # m4/focus_emmc.s TBL: the RAM copy of the icon store header (read at the first chain paint)
ICON_SLOTS = 1920               # icon store header: u16 picture[128] by capture slot; +1912 the NAM marker (a NAM preset id)
ICON_KINDS = 2176               # icon store header: u8 kind[128] by capture slot (nam.kinds; fea.ICON_KINDS)
TABLES = ("block table", "scene table", "icon header", "header")    # the small jobs of a plan: compared whole, sent last
BLT = block_look.BLT            # m4/block_look.s BLT: the RAM copy of the block table (read at the first Focus View paint)
BLT_SIZE = block_look.BL_SECS * 512
MAP_AT = 24                     # picture store header: u16 map[preset id] (set A)
ICON_MAP_AT = 144               # icon store header: u16 map[preset id]

JSON_OUT = False
CHOICE = None                   # the link this run uses (hx_link.Choice), chosen when the command is known
PACE = None                     # --pace, as given (None: HX_LINK_PACE or the link's default; floor_poke.Poke decides)


class Stop(Exception):
    def __init__(self, code, message, **extra):
        super().__init__(message)
        self.code, self.extra = code, extra


def say(event, text="", **data):
    if CHOICE is not None:
        data.setdefault("link", CHOICE.kind)
    if JSON_OUT:
        print(json.dumps(dict(event=event, message=text, **data)), flush=True)
    elif text:
        print(text, flush=True)


# ---- the plan: everything a send writes, in order --------------------------------------------------------------------

def scene_names(inp):
    """The scenes in store order: the assignment's, a theme pack's extra ones, then every other <name>.png in the folder
    (sorted), so any background can be chosen later without a send."""
    names = list(inp["assign"]["scenes"]) + [x for x in (inp["theme"] or {}).get("scenes", []) if x not in inp["assign"]["scenes"]]
    folder = inp["scenes_dir"]
    rest = sorted(os.path.splitext(f)[0] for f in os.listdir(folder) if f.lower().endswith(".png"))
    return names + [x for x in rest if x not in names]


def full_table(stored, names):
    """The scene table with all FULL_N entries (the firmware ignores an index past N, so a short table could never get a
    new preset's scene live)."""
    import bg_store
    t = bytearray(bg_store.stored_table(stored, names))
    n = struct.unpack_from("<H", t, 4)[0]
    struct.pack_into("<H", t, 4, FULL_N)
    t[8 + n:8 + FULL_N] = b"\xff" * (FULL_N - n)
    return bytes(t)


def captures_plan(inp):
    """The NAM capture pictures a send stores: every png of the capture set (nam.set, in ident order) and each slot's own
    picture / icon, each once (the same file twice is one picture). -> (pictures (pngs, {slot: index}), icons (pngs,
    {slot: index}), the record's "captures" with picture and icon indexes still relative to the first capture picture)."""
    shas, pics, icons = {}, [], []

    def add(lst, png):
        sha = shas.get(png) or fm.file_sha(png)
        if sha is None:
            raise Stop(1, f"Can't read the capture picture {png}.")
        shas[png] = sha
        if sha not in [x for x, _ in lst]:
            lst.append((sha, png))
        return sha
    set_ = inp.get("nam_set") or {}
    ident_sha = {}
    for ident in sorted(set_):
        ident_sha[ident] = add(pics, set_[ident])
        add(icons, set_[ident])
    slots = {}
    for slot, e in sorted(inp["nam"].items()):
        if e.get("ident") is not None and e.get("picture") is None:
            raise Stop(1, f"Capture slot {slot} names {e['ident']}, which is not in nam.set.")
        pic = add(pics, e["picture"]) if e.get("picture") else None
        icon = add(icons, e["icon"]) if e.get("icon") else None
        if pic or icon:
            slots[str(slot)] = {"picture": pic, "icon": icon, "ident": e.get("ident")}
    meta = (inp.get("packs") or {}).get("captures") or {}
    record = {"set": {"id": meta.get("id"), "version": meta.get("version"), "ids": sorted(set_), "sha": ident_sha}
              if set_ else None,
              "pictures": {sha: k for k, (sha, _) in enumerate(pics)}, "icons": {sha: k for k, (sha, _) in enumerate(icons)},
              "slots": slots}
    order = [x for x, _ in pics]
    iorder = [x for x, _ in icons]
    return (([png for _, png in pics], {int(k): order.index(v["picture"]) for k, v in slots.items() if v["picture"]}),
            ([png for _, png in icons], {int(k): iorder.index(v["icon"]) for k, v in slots.items() if v["icon"]}), record)


def stock_icons_available():
    return os.path.isfile(fea.STOCK_L6IA) or os.path.isfile(os.path.join(FLOOR, "m4", "stock_blocks.json"))


def plan(inp, look_a):
    """[(what, sector, bytes)] in write order, and the record a finished send leaves, in the standard order (what a send
    writes to a Floor that has nothing of it)."""
    return lay_out(inp, build_store(inp, look_a))[:2]


def build_store(inp, look_a):
    """The store's parts, whatever their places on the Floor: lay_out puts them in order."""
    import bg_store
    if not inp["scenes_dir"] or not inp["assign"]:
        raise Stop(1, "the file names no backgrounds (backgrounds.scenes_dir and assign): a send needs them")
    size = inp["size"] or 256
    if look_a:
        bg_store.use_look_a()
        size = min(size, fea.LOOK_A_SIZE)
    names = scene_names(inp)
    assign = dict(inp["assign"], scenes=names)
    theme = dict(inp["theme"], scenes=names) if inp["theme"] else None
    nam_pics, nam_icons, captures = captures_plan(inp)
    hdr, pics, spp, bgs = fea.build(size, inp["scenes_dir"], assign, theme, cutout=True, nam=nam_pics)
    hdr = bytearray(hdr)
    struct.pack_into("<H", hdr, BG_MODE, 1 if inp.get("mode") == 1 and theme else 0)
    total = len(pics) * spp
    if fea.STORE + fea.HDR_SECTORS + total > fea.ICON_STORE:
        raise Stop(1, f"{len(pics)} pictures of {size} px do not fit before the icon store: choose a smaller size")
    end = bg_store.BG_STORE + len(bgs) * bg_store.sectors_per_bg()
    if end > 0x760000:
        raise Stop(1, f"{len(bgs)} backgrounds do not fit on the card")
    icons = None
    if stock_icons_available():
        icons = fea.icons_build(inp["icon_size"] or fea.ICON_SIZE, nam=nam_icons,       # (no nam.kinds: 0s)
                                **({"kinds": inp["nam_kinds"]} if inp.get("nam_kinds") else {}))
    return {"size": size, "look_a": bool(look_a), "names": names, "hdr": bytes(hdr), "pics": pics, "spp": spp, "bgs": bgs,
            "icons": icons, "captures": captures, "nam_pics": len(nam_pics[0]), "nam_icons": len(nam_icons[0])}


def store_drawn(inp, look_a, path):
    """build_store(), with the pictures the last send drew taken from path and this one's kept there."""
    fea.DRAWN = drawn.Drawn(path)
    try:
        store = build_store(inp, look_a)
        fea.DRAWN.keep()
        return store
    finally:
        fea.DRAWN = None


def _placed(units, nam, base, count, known, hdr, slots_at):
    """The capture pictures (the last `nam` of units, `count` sectors each from sector base) where floor_index.place puts
    them for what is on the Floor (known): (units, hdr with its slot table at slots_at to match, [index of each capture
    picture])."""
    first = len(units) - nam
    at = floor_index.place([floor_index.unit_hash(u) for u in units[first:]], first,
                           {i: known.get((base + i * count, count)) for i in range(first, len(units))})
    units, moved = list(units), units[first:]
    for i, unit in zip(at, moved):
        units[i] = unit
    hdr = bytearray(hdr)
    for k in range(slots_at, slots_at + 256, 2):
        i = struct.unpack_from("<H", hdr, k)[0]
        if first <= i < len(units):
            struct.pack_into("<H", hdr, k, at[i - first])
    return units, bytes(hdr), at


def lay_out(inp, store, known=None):
    """(jobs, record, units a kind) of build_store's parts. known {(sector, sectors): hash}: what is on the Floor
    (floor_index.py), so that a capture picture already there keeps its place; none: the standard order."""
    import bg_store
    names, spp, bgs, icons, known = store["names"], store["spp"], store["bgs"], store["icons"], known or {}
    captures = dict(store["captures"])
    pics, hdr, at = _placed(store["pics"], store["nam_pics"], fea.STORE + fea.HDR_SECTORS, spp, known, store["hdr"], SLOTS)
    captures["pictures"] = {sha: at[k] for sha, k in captures["pictures"].items()}
    step = fea.floor_emmc.MAX // spp * spp
    jobs = [("clear", fea.STORE, bytes(fea.HDR_SECTORS * 512)), ("clear", fm.SECTOR, bytes(fm.SIZE))]
    if icons:
        ihdr, idata, ispp = icons
        n = ispp * 512
        iunits, ihdr, at = _placed([idata[k:k + n] for k in range(0, len(idata), n)], store["nam_icons"],
                                   fea.ICON_STORE + fea.ICON_HDR, ispp, known, ihdr, ICON_SLOTS)
        icons = ihdr, b"".join(iunits), ispp
        jobs.append(("clear", fea.ICON_STORE, bytes(fea.ICON_HDR * 512)))
        captures["icons"] = {sha: at[k] for sha, k in captures["icons"].items()}
        captures["icon_pictures"] = struct.unpack_from("<H", ihdr, 12)[0]
    else:
        captures["icons"], captures["icon_pictures"] = {}, None
    data = b"".join(pics)
    for off in range(0, len(data), step * 512):
        jobs.append(("pictures", fea.STORE + fea.HDR_SECTORS + off // 512, data[off:off + step * 512]))
    bstep = max(1, fea.floor_emmc.MAX // bg_store.sectors_per_bg()) * bg_store.sectors_per_bg()
    bdata = b"".join(bgs)
    for off in range(0, len(bdata), bstep * 512):
        jobs.append(("backgrounds", bg_store.BG_STORE + off // 512, bdata[off:off + bstep * 512]))
    if icons:
        ihdr, idata, ispp = icons
        istep = fea.floor_emmc.MAX // ispp * ispp
        for off in range(0, len(idata), istep * 512):
            jobs.append(("icons", fea.ICON_STORE + fea.ICON_HDR + off // 512, idata[off:off + istep * 512]))
    if inp["assign"].get("blocks") is not None:         # (CONTRACT 7: only a file with block looks writes their table)
        blt, _ = block_bytes(inp, {"scenes": names, "captures": captures}, hdr)
        jobs.append(("block table", block_look.BL_SEC, blt))
    jobs.append(("scene table", bg_store.STORED_SEC, full_table(inp["assign"].get("stored"), names)))
    if icons:
        jobs.append(("icon header", fea.ICON_STORE, icons[0]))
    jobs.append(("header", fea.STORE, hdr))
    h = hashlib.sha256()                        # the plan: everything but the look (a look changed meanwhile still resumes)
    for what, sector, blob in jobs:
        h.update(struct.pack("<I", sector) + (what.encode() if what in TABLES else hashlib.sha256(blob).digest()))
    record = {"format": FORMAT, "plan": h.hexdigest(), "size": store["size"], "look_a": store["look_a"], "pictures": len(pics),
              "sectors_a_picture": spp, "scenes": names, "icons": bool(icons), "cutout": True,
              "pictures_sha": fm.pictures_sha(hdr),
              "nam": {str(k): v.get("picture") for k, v in sorted(inp["nam"].items()) if v.get("picture")},
              "captures": captures, "models_dir": inp["models_dir"],
              "kinds": kinds_said(inp.get("nam_kinds")) if icons else None}
    return jobs, record, {"pictures": spp, "backgrounds": bg_store.sectors_per_bg(), "icons": icons[2] if icons else 0}


def kinds_said(kinds):
    """The capture slots' kinds as the events say them: {"<slot>": kind}, or None (none given)."""
    return None if kinds is None else {str(k): v for k, v in sorted(kinds.items())}


# ---- the Floor ---------------------------------------------------------------------------------------------------------

def choose():
    """The link HX_LINK asks for (hx_link.choose): main()'s for this run, else chosen now."""
    if CHOICE is not None:
        return CHOICE
    try:
        return hx_link.choose()
    except hx_link.LinkSettingError as e:
        raise Stop(1, f"{e}.", why="error") from None


def connect(bulk=True):
    link = choose()
    if link.kind == "bridge":
        try:
            p = fea.floor_poke.Poke(link=link) if PACE is None else fea.floor_poke.Poke(link=link, pace=PACE)
        except hx_link.BridgeError as e:
            raise Stop(1, str(e), why=e.why) from None
        except (Exception, SystemExit) as e:    # noqa: BLE001  (the Floor answered, but not as the bridge port should)
            raise Stop(1, f"The link through HX Edit did not work ({e.code if isinstance(e, SystemExit) else e}).",
                       why="error") from None
        if bulk:
            enable_bulk(p)
        return p
    try:
        p = fea.floor_poke.Poke() if PACE is None else fea.floor_poke.Poke(pace=PACE)
    except (Exception, SystemExit) as e:        # noqa: BLE001  (pyusb's errors have no common class; hx_ctl exits)
        text = str(e.code if isinstance(e, SystemExit) else e)
        if any(x in text for x in ("Access denied", "insufficient permissions", "Errno 13", "cannot claim")):
            raise Stop(1, "The Floor's USB link is in use: close HX Edit, then try again.", busy=True, why="busy") from None
        raise Stop(1, f"No Floor on USB ({text}). Turn it on, wait for the home screen, and check the cable.",
                   why="not-connected") from None
    if bulk:
        enable_bulk(p)
    return p


def enable_bulk(p):
    try:
        fea.floor_poke.reject_lt_write(p, "writing to the Floor")
        p.enable_bulk()
    except hx_link.BridgeError:
        p.close()
        raise
    except (Exception, SystemExit) as e:        # noqa: BLE001
        p.close()
        if isinstance(e, SystemExit):
            raise
        raise Stop(1, f"The Floor did not take the fast transfer ({e}). Is HX Unbound firmware with the screen mirror on it, "
                      f"and is it a version these tools know?", why="no-developer-file") from None


class Card:
    """What a send looks at first, in one peek window: the headers and tables, the manifest and the picture index."""

    def __init__(self, p, seen=None):
        import bg_store
        spans = {"header": (fea.STORE, fea.HDR_SECTORS), "icon header": (fea.ICON_STORE, fea.ICON_HDR),
                 "block table": (block_look.BL_SEC, block_look.BL_SECS), "scene table": (bg_store.STORED_SEC, 2),
                 "manifest": (fm.SECTOR, fm.SECTORS), "background": (bg_store.BG_STORE, 1),
                 0: (floor_index.SLOTS[0], floor_index.SLOT_SECTORS), 1: (floor_index.SLOTS[1], floor_index.SLOT_SECTORS)}
        self.at = dict(zip(spans, fea.floor_emmc.read_many(p, list(spans.values()), seen=seen)))

    def refuse(self, blocks, begun=False):
        """Refuse to write over anything that is not one of our stores (or blank). blocks: the block table's sectors too
        (a send that writes them). Backgrounds without a header are ours when a send stopped there: this PC has its record
        (begun), or the Floor its mark or a picture index."""
        import bg_store
        for key, magic, what in (("header", fea.MAGIC, "picture store"), ("icon header", b"HXPI", "icon store"),
                                 ("scene table", bg_store.STORED_MAGIC, "scene table"),
                                 *([("block table", block_look.MAGIC, "block table")] if blocks else [])):
            d = self.at[key][:512]
            if any(d) and d[:4] != magic:
                raise Stop(1, f"The Floor's {what} sectors hold something else: refusing to write over them.")
        if any(self.at["background"]) and self.at["header"][:4] != fea.MAGIC and not (
                begun or self.marked() or any(floor_index.parse(self.at[k]) for k in (0, 1))):
            raise Stop(1, "The Floor's background sectors hold something else: refusing to write over them.")
        if self.manifest()[0] == "foreign":
            raise Stop(1, "The Floor's manifest sectors hold something else: refusing to write over them.")

    def manifest(self):
        """(floor_manifest.parse's state, checked against the store's header; the manifest)"""
        state, man, _ = fm.parse(self.at["manifest"])
        return fm.check(state, man, self.at["header"]), man

    def marked(self):
        """The name in an unfinished send's open mark (floor_index.py), or None."""
        return floor_index.marked(self.at["manifest"])

    def index(self):
        """(slot, {(sector, sectors): hash or None}, digest) of the picture index that counts: the one a finished send's manifest
        or the open mark names; (None, None, None) when there is none, or it is not the one named."""
        state, man = self.manifest()
        name = man.get("index") if state == "ok" else self.marked()
        for slot in (0, 1):
            got = floor_index.parse(self.at[slot])
            if name and got and got[1] == name[:2 * floor_index.HASH]:
                return slot, *got
        return None, None, None

    def blank(self, key):
        return not any(self.at[key])


def partial_path(record):
    return record + ".partial"


def drawn_path(record):
    return record + ".drawn"


def cancel_path(record):
    return record + ".cancel"


def load_partial(record_path):
    try:
        part = json.load(open(partial_path(record_path), encoding="utf-8"))
        return part if isinstance(part, dict) else {}
    except (OSError, ValueError):
        return {}


def units_of(jobs, sizes):
    """[(job number, what, sector, bytes)] for every picture, background and icon of the jobs, in order."""
    out = []
    for k, (what, sector, blob) in enumerate(jobs):
        n = sizes.get(what, 0) * 512
        for off in range(0, len(blob), n) if n else ():
            out.append((k, what, sector + off // 512, blob[off:off + n]))
    return out


def sent_before(part, card, jobs, record, units):
    """{(sector, sectors): hash} that a send stopped part way has written, from RECORD.partial, or None: only when the Floor is as
    that send left it. A send of today's tool: the open mark names the index it began with. One of a tool without an
    index: the manifest is blank and the picture header too (or it is this plan's own: cut off in its last step)."""
    if not part.get("plan") or part.get("index") != card.marked():
        return None
    if part.get("index") is None and (fm.parse(card.at["manifest"])[0] != "none" or not
                                      (card.blank("header") or card.at["header"] == jobs[-1][2])):
        return None
    try:
        if "wrote" in part:
            return {(int(s), int(n)): bytes.fromhex(h) for s, (n, h) in part["wrote"].items()}
        if part.get("plan") == record["plan"] and 0 <= part.get("done", 0) <= len(jobs):
            return {(s, len(b) // 512): floor_index.unit_hash(b) for k, _, s, b in units if k < part["done"]}
    except (AttributeError, TypeError, ValueError):
        pass
    return None


def sample(units):
    """One sector of each unit [(.., sector, bytes)], another one each time: [(sector, its 512 bytes)]. A sector of one
    colour (the see-through edge of most pictures) would say little, so one with a picture in it when there is one."""
    out = []
    for *_, sector, blob in units:
        order = list(range(len(blob) // 512))
        random.shuffle(order)
        pick = next((i for i in order if blob[i * 512:i * 512 + 510] != blob[i * 512 + 2:i * 512 + 512]), order[0])
        out.append((sector + pick, blob[pick * 512:pick * 512 + 512]))
    return out


def differs(p, spans):
    """The first (sector, bytes) of spans that the card does not hold, or None. The Floor compares them itself when it can
    (floor_check.py); the windows decide when it cannot, or finds a difference."""
    if floor_check.same(p, spans):
        return None
    got = fea.floor_emmc.read_spans(p, [(s, len(b) // 512) for s, b in spans])
    return next((span for span, g in zip(spans, got) if g != span[1]), None)


class Todo:
    """What a send has to write to a Floor (card: what was read there): the pieces, and what is there already.

    A picture, background or icon is left out only when all of this holds: the index on the Floor that its manifest (or an
    unfinished send's mark) names has this very content's hash for this very place, or the send that stopped there wrote
    it; and one of its sectors, picked anew each time, was read from the card and is the same. One that differs, and
    nothing on the Floor is believed: everything is written. The headers and tables are compared whole."""

    def __init__(self, p, inp, store, card, part, full):
        self.card, self.full = card, "asked" if full else None
        jobs, record, sizes = lay_out(inp, store)
        units = units_of(jobs, sizes)
        wrote = sent_before(part, card, jobs, record, units)
        begun, wrote = wrote is not None, wrote or {}
        if full:                                        # (only what a stopped full send wrote itself)
            known, wrote = {}, wrote if part.get("full", True) else {}
        else:
            known = {at: h for at, h in (card.index()[1] or {}).items() if h}
        known.update(wrote)
        if known:
            jobs, record, sizes = lay_out(inp, store, known)
            units = units_of(jobs, sizes)
        key = lambda u: (u[2], len(u[3]) // 512)
        self.hashes = {key(u): floor_index.unit_hash(u[3]) for u in units}
        skip = [u for u in units if known.get(key(u)) == self.hashes[key(u)]]
        if skip:
            say("progress", "Checking what is on the Floor already ...", phase="prepare", done=0, total=0)
            if differs(p, sample(skip)):
                skip, wrote, known, self.full = [], {}, {}, "changed"
                jobs, record, sizes = lay_out(inp, store)
                units = units_of(jobs, sizes)
                self.hashes = {key(u): floor_index.unit_hash(u[3]) for u in units}
        if not skip and not self.full:
            self.full = "not-known"
        self.jobs, self.record, self.units, self.skip = jobs, record, units, skip
        there = {key(u) for u in skip}
        self.wrote = {at: h for at, h in wrote.items() if at in there and self.hashes[at] == h}
        self._pieces(there, begun)

    def _pieces(self, there, begun):
        """self.pieces [(job number, what, sector, bytes, [units])], and what to write in front of them. begun: this PC's
        record of a stopped send is the Floor's."""
        card, jobs = self.card, self.jobs
        data, tables, last = [], [], None
        for k, what, sector, blob in self.units:
            at = (sector, len(blob) // 512)
            if at in there:
                last = None
            elif last and last[0] == k:
                last[3] += blob
                last[4].append(at)
            else:
                last = [k, what, sector, bytearray(blob), [at]]
                data.append(last)
        data = [(k, what, sector, bytes(blob), ats) for k, what, sector, blob, ats in data]
        icons = any(what == "icons" for _, what, *_ in data)
        slot, held, _ = card.index()
        todo = {at for *_, ats in data for at in ats}
        # The send that stopped here left the headers cleared and its mark, and nothing it knew is about to be written over:
        # this one just goes on. (A tool without an index: a blank manifest instead of the mark.)
        going = card.blank("header") and (card.blank("icon header") or not icons) and (
            held is not None and card.marked() and set(held) == set(self.hashes) and not any(held[at] for at in todo)
            or card.blank("manifest") and begun)
        self.going = bool(data and going or self.wrote)
        self.index_piece, self.index_at = None, slot
        self.mark = card.marked()
        first = []
        if data and not going:
            self.wrote, self.going = {}, False
            self.index_at = 0 if slot == 1 else 1
            blob, digest = floor_index.pack([(*at, h if at in there else None) for at, h in self.hashes.items()])
            if blob is None or not all(floor_index.ours(card.at[k]) for k in (0, 1)):
                self.mark = self.index_at = None        # (no room for an index: the next send writes everything)
            else:
                self.mark = floor_index.new_name(digest)
                self.index_piece = (floor_index.SLOTS[self.index_at], blob)
            first = [k for k, (what, sector, _) in enumerate(jobs) if what == "clear" and (sector != fea.ICON_STORE or icons)]
        for k, (what, sector, blob) in enumerate(jobs):
            if what in TABLES:
                cleared = data and (what == "header" and not going or what == "icon header" and not going and icons)
                if self.full and not self.going or cleared or card.at[what] != blob:
                    tables.append((k, what, sector, blob, []))
        if tables and not data and card.manifest()[0] == "ok":      # (headers and tables alone: written in place, as a look
            first = [1]                                             # does; the manifest says first that a send is under way)
            if slot is not None:
                self.mark = floor_index.new_name(card.manifest()[1]["index"])
        clear = [(k, "clear", jobs[k][1], jobs[k][2], []) for k in first]
        if self.mark:
            clear = [(k, what, sector, floor_index.mark(self.mark, fm.SIZE) if sector == fm.SECTOR else blob, ats)
                     for k, what, sector, blob, ats in clear]
        self.pieces = clear + data + tables

    def finish_index(self):
        """(digest or None, [(sector, bytes)] to write first) for the manifest of the finished send."""
        blob, digest = floor_index.pack([(*at, h) for at, h in self.hashes.items()])
        slot, _, held = self.card.index()
        if blob is None or not all(floor_index.ours(self.card.at[k]) for k in (0, 1)):
            return None, []
        if self.index_piece is None and held == digest:
            return digest, []
        return digest, [(floor_index.SLOTS[0 if self.index_at == 1 else 1], blob)]

    def there(self):
        """What is on the Floor already and is not sent, for the events (without what a stopped send of this one wrote)."""
        skip = [u for u in self.skip if (u[2], len(u[3]) // 512) not in self.wrote]
        return {"skipped": sum(len(u[3]) for u in skip),
                "skipped_units": {what: sum(u[1] == what for u in skip) for what in ("pictures", "backgrounds", "icons")},
                "full": self.full}


def send(inp, record_path, look_a, full=False):
    t0 = time.time()
    say("progress", "Getting the pictures ready ...", phase="prepare", done=0, total=0)
    try:
        os.remove(cancel_path(record_path))
    except OSError:
        pass
    p = connect()
    pacer = getattr(p, "pacer", None)
    try:
        seen = {**floor_check.ahead(p), **({fea.LOOK_A_AT: fea.LOOK_A_BYTES} if look_a is None else {})}
        card = Card(p, seen)
        part = load_partial(record_path)
        card.refuse(inp["assign"].get("blocks") is not None, begun=bool(part.get("plan")))
        if look_a is None:
            look_a = fea.look_a_in(seen[fea.LOOK_A_AT])
        with concurrent.futures.ThreadPoolExecutor(1) as beside:        # (the Floor's side needs none of it)
            coming = beside.submit(store_drawn, inp, look_a, drawn_path(record_path))
            floor_check.start(p, seen)
            floor_unpack.start(p)
            while not coming.done():                    # (the Floor drops a link that is silent for 4 s: heartbeats)
                p.ctl.ed.idle(0.1)
            store = coming.result()
        todo = Todo(p, inp, store, card, part, full)
        del store
        jobs, record, pieces, wrote, there = todo.jobs, todo.record, todo.pieces, todo.wrote, todo.there()
        waiting = [k for k, *_ in pieces]               # the pieces' jobs not yet known to be written
        tables = next(k for k, (what, _, _) in enumerate(jobs) if what in TABLES)
        done_bytes = sum(512 * n for _, n in wrote)
        total, sent = done_bytes + sum(len(blob) for _, _, _, blob, _ in pieces), 0

        def keep():
            """RECORD.partial: done and plan are what a tool without an index goes on from (all jobs before it are on the
            card; never past the first table, as plan does not say what the tables hold), index and wrote what this one
            does."""
            with open(partial_path(record_path), "w", encoding="utf-8") as f:
                json.dump({"plan": record["plan"], "done": min([*waiting, tables]), "jobs": len(jobs),
                           "index": todo.mark, "full": todo.full == "asked",
                           "wrote": {s: [n, h.hex()] for (s, n), h in wrote.items()}}, f)

        def written(n):
            """Piece n is on the card (the Floor said so): only now the record and the line count it."""
            nonlocal done_bytes, sent
            if n is None:                               # (the picture index)
                return
            k, what, _, blob, ats = pieces[n]
            waiting.remove(k)
            wrote.update((at, todo.hashes[at]) for at in ats)
            done_bytes += len(blob)
            sent += len(blob)
            keep()
            rate = sent / max(0.001, time.time() - t_send)
            say("progress", f"  {what}: {done_bytes / 1e6:6.1f} / {total / 1e6:.1f} MB", phase=what, done=done_bytes,
                total=total, rate=round(rate), eta=round((total - done_bytes) / rate) if rate else None)

        resumed, start = todo.going, min(waiting, default=len(jobs))
        say("progress", f"{len(pieces)} pieces, {(total - done_bytes) / 1e6:.1f} MB"
            + (f", going on from piece {start + 1}" if resumed and pieces else "")
            + (f"; {there['skipped'] / 1e6:.1f} MB are on the Floor already" if there["skipped"] else ""),
            phase="start", done=done_bytes, total=total, resumed=resumed, pictures=record["pictures"],
            backgrounds=len(record["scenes"]), size=record["size"], look_a=record["look_a"], pace=duty(), **there)
        t_send = time.time()
        w = fea.floor_emmc.Writer(p, written)
        w.ahead([(sector, blob) for _, _, sector, blob, _ in pieces])
        if pieces:
            keep()
        for n, (k, what, sector, blob, _) in enumerate(pieces):
            if os.path.exists(cancel_path(record_path)):
                os.remove(cancel_path(record_path))
                w.finish()                              # (the last piece's result: it counts too)
                raise Stop(2, "Stopped. Sending again goes on where it stopped.", done=done_bytes, total=total)
            if n == 0 and todo.index_piece:
                w.write(*todo.index_piece)
            w.write(sector, blob, n)
        w.finish()
        if pieces:
            say("progress", "Checking what was written ...", phase="check", done=total, total=total)
            check(p, jobs, pieces, todo)
        digest, first = todo.finish_index()             # last: a manifest = a finished send
        manifest = fm.build(record, inp.get("packs"), index=digest)
        state, old = card.manifest()
        if pieces or first or state != "ok" or dict(old, written=0) != dict(manifest, written=0):
            manifest = fm.write(p, fea.floor_emmc, manifest, first)
        else:
            manifest = old
        now = {what: blob for what, _, blob in jobs if what in TABLES}
        ram = shown(p, now)
        listed = list_again(p, now["icon header"]) if "icon header" in now else None
    finally:
        p.close()
    record["packs"] = dict(manifest["packs"], names=manifest["names"], by=manifest["by"])
    record["written"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    record["seconds"] = round(time.time() - t0)
    save_record(record_path, record)
    try:
        os.remove(partial_path(record_path))
    except OSError:
        pass
    what = f"{record['pictures']} pictures, {len(record['scenes'])} backgrounds{', icons' if record['icons'] else ''}"
    say("done", (f"Sent and checked in {record['seconds']} s: {what}. " if pieces else
                 f"Nothing to send: the Floor has all of it already ({what}; checked in {record['seconds']} s). ")
        + ("Restart the Floor to see them." if "restart" in ram else "They show without a restart."),
        ram=ram[0], icons_ram=ram[1], list_ram=listed, **{k: record[k] for k in (
            "pictures", "size", "look_a", "icons", "seconds")}, backgrounds=len(record["scenes"]), manifest=manifest,
        kinds=record.get("kinds"), sent=sent, **there,
        pace=pacer.duty if pacer else duty(), paused=round(pacer.paused, 1) if pacer else 0,
        check="windows" if getattr(p, "check_note", None) else "floor")


def shown(p, tables):
    """floor_refresh.show(). The send is finished: whatever goes wrong here only means that the Floor needs its restart."""
    say("progress", "Showing the new pictures ...", phase="show")
    try:
        return floor_refresh.show(p, sys.modules[__name__], tables)
    except (Exception, SystemExit) as error:            # noqa: BLE001
        sys.stderr.write(f"the pictures wait for a restart: {error}\n")
        return "restart", "restart"


def list_again(p, header):
    """floor_list.again(): the NAM list with the kinds in the card's icon store header, without a restart. The kinds are on
    the card: whatever goes wrong here only means that the list has them after the Floor's restart."""
    try:
        return floor_list.again(p, header)
    except floor_list.Busy:
        return "waits"
    except (Exception, SystemExit) as error:            # noqa: BLE001
        sys.stderr.write(f"the NAM list waits for a restart: {error}\n")
        return "restart"


def check(p, jobs, pieces, todo):
    """Read back from the card: the headers and tables whole (written or not); a sector of every picture, background and
    icon that was written; both ends of the first, the last and a middle piece of each kind."""
    spans = [(sector, blob, what) for what, sector, blob in jobs if what in TABLES]
    units = {(u[2], len(u[3]) // 512): u for u in todo.units}
    fresh = [units[at] for *_, ats in pieces for at in ats]
    spans += [(s, b, u[1]) for (s, b), u in zip(sample(fresh), fresh)]
    by_kind = {}
    for _, what, sector, blob, ats in pieces:
        if ats:
            by_kind.setdefault(what, []).append((sector, blob))
    for what, some in by_kind.items():
        for k in sorted({0, len(some) // 2, len(some) - 1}):
            sector, blob = some[k]
            n = min(8, len(blob) // 512)
            spans += [(sector, blob[:n * 512], what), (sector + len(blob) // 512 - n, blob[-n * 512:], what)]
    bad = differs(p, [(s, b) for s, b, _ in spans])
    if bad:
        what = next(w for s, b, w in spans if (s, b) == bad)
        raise Stop(1, f"Read back of the {what} at sector {bad[0]:#x} differs: send again.")


# ---- the look: a few header bytes and the scene table -------------------------------------------------------------------

def capture_slots(inp, record):
    """(picture slot table, icon slot table or None, the record's new slots, missing) for the file's nam.slots against the
    capture pictures on the Floor (RECORD's captures). None for the tables: nothing to change (a store sent before the
    capture set whose slots are the file's). missing: the slots' pictures that are not on the Floor (an ident, or a file
    name); those slots keep what they show, the others change."""
    cap = record.get("captures")
    if not inp.get("nam_given"):                        # the file says nothing of the capture slots: they stay as they are
        return None, None, None, []
    if not isinstance(cap, dict):                       # a send from before the capture set: its slots can't change by a look
        # (they stay as sent, and the rest of the look goes on, as before the capture set: editors from before it list
        # every capture slot in every look file. A changed slot is named in missing_captures: it needs a send)
        want = {str(k): v["picture"] for k, v in inp["nam"].items() if v.get("picture")}
        if want == (record.get("nam") or {}) and not any(v.get("ident") and not v.get("picture") for v in inp["nam"].values()):
            return None, None, None, []
        old = record.get("nam") or {}
        return None, None, None, sorted({v.get("ident") or os.path.basename(v.get("picture") or "") or str(k)
                                         for k, v in inp["nam"].items() if old.get(str(k)) != v.get("picture")} |
                                        {f"slot {k}" for k in old if int(k) not in inp["nam"]})
    st = cap.get("set") or {}
    shas = {}
    missing = set()

    def key(e, kind, have, lost):
        if e.get("ident") is not None:
            sha = (st.get("sha") or {}).get(e["ident"])
            if sha is None or sha not in have:
                lost.append(e["ident"])
            return sha
        png = e.get(kind)
        if not png:
            return None
        sha = shas.get(png) or fm.file_sha(png)
        shas[png] = sha
        if sha is None or sha not in have:
            lost.append(os.path.basename(png))
        return sha
    # A look changes only the slots the file lists: one left out keeps what the record says it shows. (HX Edit Unbound
    # lists the slots it remembers; one renamed on the Floor and not read back yet, or all of them when its memory file is
    # lost, must not lose its picture.) A slot listed as null, or without a picture, gets none (0xffff).
    slots = {str(k): dict(v) for k, v in (cap.get("slots") or {}).items() if isinstance(v, dict)}
    for slot, e in sorted(inp["nam"].items()):
        lost = []
        pic = key(e, "picture", cap["pictures"], lost)
        icon = key(e, "icon", cap["icons"], lost) if cap.get("icons") else None
        if lost:                                        # (its picture is not on the Floor: the slot keeps what it shows,
            missing.update(lost)                        # and only a send brings it; the rest of the look goes on)
            continue
        if pic or icon:
            slots[str(slot)] = {"picture": pic, "icon": icon, "ident": e.get("ident")}
        else:
            slots.pop(str(slot), None)
    tab = [0xFFFF] * 128
    itab = [0xFFFF] * 128
    for slot, v in slots.items():
        if v.get("picture") in cap["pictures"]:
            tab[int(slot) - 1] = cap["pictures"][v["picture"]]
        if v.get("icon") in (cap.get("icons") or {}):
            itab[int(slot) - 1] = cap["icons"][v["icon"]]
    return (struct.pack("<128H", *tab), struct.pack("<128H", *itab) if cap.get("icons") else None, slots, sorted(missing))


def look_bytes(inp, record):
    """(set A slots, set B slots or None, mode, scene table) for the file's look against the scenes on the Floor."""
    import bg_store
    names = record["scenes"]
    asg = inp["assign"]
    used = [asg.get("default"), *asg.get("category", {}).values(), *asg.get("preset", {}).values(), *asg.get("stored", {}).values()]
    used += [b.get("scene") for row in (asg.get("blocks") or {}).values() for b in row.values()]
    if inp["theme"]:
        th = inp["theme"]
        used += [th.get("default"), *th.get("category", {}).values(), *th.get("preset", {}).values()]
    missing = sorted({x for x in used if x is not None and x not in names})
    caps = capture_slots(inp, record)[3]
    # (a capture picture not on the Floor holds back only its own slot: look() says so with the rest. A scene not there
    # stops the whole look, as before the capture set)
    if missing:
        raise Stop(3, f"Not on the Floor yet: {', '.join(missing + caps)}. Send to Floor first.", missing=missing + caps,
                   missing_scenes=missing, missing_captures=caps)
    cats, syms = bg_store.categories()
    import art_map
    n = len(art_map.build()["symbols"])
    _, slots_a = bg_store.resolve(dict(asg, scenes=names), n, cats, syms)
    slots_b = bg_store.resolve(dict(inp["theme"], scenes=names), n, cats, syms)[1] if inp["theme"] else None
    mode = 1 if inp.get("mode") == 1 and slots_b else 0
    return (bytes(0xFF if s is None else s for s in slots_a),
            None if slots_b is None else bytes(0xFF if s is None else s for s in slots_b),
            mode, full_table(asg.get("stored"), names))


def patched_header(hdr, slots_a, slots_b, mode, nam_tab=None):
    import bg_store
    new = bytearray(hdr)
    if nam_tab is not None:
        new[SLOTS:SLOTS + 256] = nam_tab
    new[BG_SLOTS:BG_SLOTS + len(slots_a)] = slots_a
    struct.pack_into("<H", new, BG_MODE, mode)
    if slots_b is not None:
        new[bg_store.SETB_SLOT:bg_store.SETB_SLOT + len(slots_b)] = slots_b
    return bytes(new)


def block_bytes(inp, rec, hdr):
    """(the block table the file's look makes (block_look.table: BLT_SIZE bytes), or None when the file says nothing of
    block looks (assign.blocks left out); the pictures it names that are not on the Floor, which those entries go without).
    rec: the record's "scenes" and "captures"; hdr: the picture store header (its map gives a model's picture). Stop 1
    "block-table-full" past block_look.MAX entries: nothing is written (look_bytes has stopped on a scene not there)."""
    import bg_store
    blocks = (inp.get("assign") or {}).get("blocks")
    if blocks is None:
        return None, []
    names = rec["scenes"]
    lost = sorted({b["scene"] for row in blocks.values() for b in row.values() if b.get("scene") not in (None, *names)})
    if lost:                                            # (look_bytes stops first for a look; a send's plan here)
        raise Stop(3, f"Not on the Floor yet: {', '.join(lost)}. Send to Floor first.", missing=lost, missing_scenes=lost,
                   missing_captures=[])
    _, syms = bg_store.categories()
    n_pics, n_ids = struct.unpack_from("<H", hdr, 6)[0], struct.unpack_from("<H", hdr, 18)[0]
    cap = rec.get("captures") if isinstance(rec.get("captures"), dict) else {}

    def pids(symbol):                                   # (a symbol without Mono / Stereo: both)
        return [pid for pid, x in enumerate(syms) if x in (symbol, symbol + "Mono", symbol + "Stereo")]
    entries, missing = {}, set()
    for stored, row in sorted(blocks.items(), key=lambda x: int(x[0])):
        for who, choice in sorted(row.items()):
            keys = [block_look.NAM_WHO | int(who[5:])] if who.startswith("slot:") else pids(who)
            if not keys:
                missing.add(who)                        # (a model this Floor's firmware does not know)
                continue
            scene = block_look.MODEL_SCENE if choice.get("default") else \
                names.index(choice["scene"]) if choice.get("scene") is not None else block_look.NO_SCENE
            pic = block_look.NO_PICTURE
            if choice.get("picture"):
                kind, _, name = choice["picture"].partition(":")
                if kind == "model":
                    ids = [i for i in pids(name) if i < n_ids]
                    got = struct.unpack_from("<H", hdr, MAP_AT + 2 * ids[0])[0] if ids else 0xFFFF
                else:
                    sha = ((cap.get("set") or {}).get("sha") or {}).get(name)
                    got = (cap.get("pictures") or {}).get(sha, 0xFFFF) if sha else 0xFFFF
                if got == 0xFFFF or got >= n_pics:
                    missing.add(choice["picture"])
                else:
                    pic = got
            if scene == block_look.NO_SCENE and pic == block_look.NO_PICTURE:
                continue
            for k in keys:
                entries[block_look.key(int(stored), k)] = block_look.value(scene, pic)
    try:
        return block_look.table(entries), sorted(missing)
    except ValueError:
        raise Stop(1, f"The Floor holds {block_look.MAX} block looks; this look has {len(entries)}. Take some off first.",
                   why="block-table-full", count=len(entries), limit=block_look.MAX) from None


def blt_ok(blob):
    """The RAM (or card) bytes hold a block table this tool writes (format 1): the firmware has read one there."""
    return blob is not None and block_look.parse(blob) is not None


def blt_writes(old, new, bulk=False):
    """[(address, bytes)] that make the block table's RAM copy `old` into `new`: the entries Focus View scans (up to the
    new count), then the count; when the count goes down, the count first. So no scan reads past entries written (a
    look half written shows for one draw at most)."""
    oc, nc = struct.unpack_from("<H", old, 4)[0], struct.unpack_from("<H", new, 4)[0]
    body = _diff(BLT, 8, old[8:8 + 8 * nc], new[8:8 + 8 * nc])
    if bulk:
        body = _bulk_runs(body, [(BLT + 8, new[8:8 + 8 * nc])])
    head = [(BLT + 4, new[4:6])] if oc != nc else []   # (the whole count; a count half written is past MAX or lower:
    return head + body if nc < oc else body + head      # the firmware checks count <= MAX)


def firmware_has_blocks(p):
    """The identify query says this firmware has the block table: "blk" in feat (unbound_info; only built with "art").
    ver says nothing about it: no build means the block table by a version number. Read only, one request."""
    try:
        reply = floor_info.identify(p.ctl)
    except hx_link.BridgeError:
        raise
    except Exception:                           # noqa: BLE001  (no answer: as a firmware without it)
        return False
    feat = (reply or {}).get("feat")
    return isinstance(feat, list) and "blk" in feat and "art" in feat


def ram_writes(ram_hdr, ram_stb, new_hdr, table, set_b, nam_slots=False):
    """[(address, bytes)]: the look bytes that differ between the RAM copies and what they must become. The rows word Look A
    set (LOOK_A_ROWS_AT) and everything outside the slot bytes, the mode, the capture slot table, the maps' entries at the
    NAM blocks' preset ids and the scene table are never included."""
    import bg_store
    out = []
    n = struct.unpack_from("<H", new_hdr, 18)[0]
    spans = [(MAP_AT + 2 * pid, MAP_AT + 2 * pid + 2) for pid in fea.NAM_PIDS if pid < n]    # (clear_nam_maps)
    spans += [(BG_MODE, BG_MODE + 2), (BG_SLOTS, BG_SLOTS + n)]
    if nam_slots:
        spans.insert(0, (SLOTS, SLOTS + 256))
    if new_hdr[bg_store.SETB_SLOT:bg_store.SETB_SLOT + 4] != b"\0\0\0\0" or ram_hdr[bg_store.SETB_SLOT:bg_store.SETB_SLOT + 4] != b"\0\0\0\0":
        spans.append((bg_store.SETB_SLOT, bg_store.SETB_SLOT + n))
    if _has_set_b(new_hdr, n):
        spans += [(bg_store.SETB_MAP + 2 * pid, bg_store.SETB_MAP + 2 * pid + 2) for pid in fea.NAM_PIDS if pid < n]
    for lo, hi in spans:
        assert not (lo <= LOOK_A_ROWS_AT < hi)
        out += _diff(HDR, lo, ram_hdr[lo:hi], new_hdr[lo:hi])
    if ram_stb is not None:
        out += _diff(STB, 4, ram_stb[4:8 + FULL_N], table[4:8 + FULL_N])
    return out


def _diff(base, lo, old, new):
    """Runs of differing bytes as (address, bytes), runs closer than 16 bytes merged."""
    out, k = [], 0
    while k < len(new):
        if old[k] == new[k]:
            k += 1
            continue
        j = k
        last = k
        while j < len(new) and j - last < 16:
            if old[j] != new[j]:
                last = j
            j += 1
        out.append((base + lo + k, bytes(new[k:last + 1])))
        k = last + 1
    return out


def ram_state(p):
    """(RAM header, RAM scene table or None, RAM block table or None) as Focus View holds them now, from one peek window;
    None for the header when it has not read the store (Focus View not opened since the restart, or no store when it
    did), None for the block table when the firmware has none there (blt_ok)."""
    import floor_peek
    pk = floor_peek.Peek(p.ctl)
    try:
        w = pk.window(HDR)
    finally:
        pk.close()
    return ram_copies(w)


RAM_COPIES = (HDR, BLT - HDR + BLT_SIZE)        # (floor_emmc.read_many's ram: the three next to each other)


def ram_copies(w):
    """ram_state()'s answer, of the bytes from HDR on."""
    hdr = w[:fea.HDR_SECTORS * 512]
    stb = w[STB - HDR:STB - HDR + 1024]
    blt = w[BLT - HDR:BLT - HDR + BLT_SIZE]
    return (hdr if hdr[:4] == fea.MAGIC else None), (stb if stb[:4] == b"HXSB" else None), (blt if blt_ok(blt) else None)


def save_record(path, rec):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(rec, f, indent=1)
    os.replace(path + ".tmp", path)


def load_record(path):
    try:
        rec = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        raise Stop(4, "Nothing has been sent to this Floor from here yet: Send to Floor first.", never=True) from None
    if rec.get("format") != FORMAT or not rec.get("cutout"):
        raise Stop(4, "The Floor's pictures were not sent for live looks: Send to Floor first.")
    return rec


def _has_set_b(hdr, n):
    """The picture store header has set B (a theme pack): its map or slots hold anything (a header without them has
    zeros there)."""
    import bg_store
    return any(hdr[bg_store.SETB_MAP:bg_store.SETB_MAP + 2 * n]) or any(hdr[bg_store.SETB_SLOT:bg_store.SETB_SLOT + n])


def clear_nam_maps(hdr):
    """The picture store header with no picture (0xffff) at the NAM blocks' preset ids (fea.NAM_PIDS, those below the
    header's count) in set A's map and, when the header has set B, in set B's: as a send writes it."""
    import bg_store
    n = struct.unpack_from("<H", hdr, 18)[0]
    out = fea.clear_nam_map(hdr, MAP_AT, n)
    return fea.clear_nam_map(out, bg_store.SETB_MAP, n) if _has_set_b(hdr, n) else out


def clear_icon_nam_map(ihdr):
    """The icon store header (or its first sectors) with no picture at the NAM blocks' preset ids in its map
    (fea.ICON_NAM_NONE)."""
    return fea.clear_nam_map(ihdr, ICON_MAP_AT, struct.unpack_from("<H", ihdr, 6)[0], fea.ICON_NAM_NONE)


def _old_nam_icons(ihdr):
    """The pictures the icon map holds at the NAM blocks' preset ids (a store sent by older tools: their own pictures
    there, and every capture slot with no icon pointed at the NAM block's): only picture indexes (below the store's
    picture count), never 0xffff or fea.ICON_NAM_NONE."""
    n, count = struct.unpack_from("<H", ihdr, 6)[0], struct.unpack_from("<H", ihdr, 12)[0]
    return {v for v in (struct.unpack_from("<H", ihdr, ICON_MAP_AT + 2 * pid)[0] for pid in fea.NAM_PIDS if pid < n)
            if v < count}


def _no_old_fill(tab, old):
    """The capture slot table tab with every slot that points at one of the pictures `old` set to 0xffff (no icon)."""
    return struct.pack("<128H", *[0xFFFF if v in old else v for v in struct.unpack("<128H", tab)])


def icons_target(ihdr, icon_tab=None, kinds=None):
    """The icon store header's first sectors (ihdr) as every look leaves them (look and live): no picture at the NAM ids
    in its map, the capture slot table icon_tab (None: the header's own), and no slot pointing at a picture that map had
    at a NAM id (_old_nam_icons); kinds ({slot: kind}, nam.kinds): those slots' kind bytes (ICON_KINDS), the others as
    they are (None: all as they are). The Floor reads the kinds from the card itself, once a boot (m4/amp_list.s) and
    when list_again() has it read them once more: no RAM copy is written."""
    new = bytearray(clear_icon_nam_map(ihdr))
    tab = icon_tab if icon_tab is not None else bytes(ihdr[ICON_SLOTS:ICON_SLOTS + 256])
    new[ICON_SLOTS:ICON_SLOTS + 256] = _no_old_fill(tab, _old_nam_icons(ihdr))
    for slot, k in (kinds or {}).items():
        new[ICON_KINDS + int(slot) - 1] = k
    return bytes(new)


def icon_ram_writes(ram, card, icon_tab=None):
    """[(address, bytes)] that make the chain icons' RAM copy (ram: its first ICON_SLOTS + 256 bytes) as a look leaves it:
    the capture slot table (icon_tab, else the copy's own) without the old pictures the copy's map or the card's header
    (card, as it was before this look) names, then the map entries at the NAM ids: in that order, so a look cut off between
    them still finds the old pictures in the map the next time."""
    tab = icon_tab if icon_tab is not None else bytes(ram[ICON_SLOTS:ICON_SLOTS + 256])
    tab = _no_old_fill(tab, _old_nam_icons(ram) | _old_nam_icons(card))
    new = clear_icon_nam_map(ram)
    return (_diff(ICON_RAM, ICON_SLOTS, ram[ICON_SLOTS:ICON_SLOTS + 256], tab) +
            _diff(ICON_RAM, ICON_MAP_AT, ram[ICON_MAP_AT:ICON_SLOTS], new[ICON_MAP_AT:ICON_SLOTS]))


class LookedAt:
    """What a look needs of the Floor, read in one peek window (~2 s each): the headers, the manifest and the tables on the
    card, and the copies of them in RAM. read() and write() are floor_emmc's; what is written here is read back from here,
    as the Floor said that it wrote it. floor_check's command does the checking of the writes from then on, where it can."""
    RAM = (RAM_COPIES, (ICON_RAM, ICON_SLOTS + 256))

    def __init__(self, p):
        self.spans, self.wrote = [(fea.STORE, fea.HDR_SECTORS), (fea.ICON_STORE, ICON_SECTORS), (fm.SECTOR, 16)], False
        seen = floor_check.ahead(p)
        *card, copies, icons = fea.floor_emmc.read_many(p, self.spans, seen=seen, ram=self.RAM)
        self.held, self.copies = [bytearray(data) for data in card], (copies, icons)
        floor_check.start(p, seen)

    def _place(self, sector, count):
        """(the span's bytes, where in them), or None: not read here."""
        for (first, n), data in zip(self.spans, self.held):
            if first <= sector and sector + count <= first + n:
                return data, (sector - first) * 512
        return None

    def read(self, p, sector, count):
        data, at = self._place(sector, count)
        return bytes(data[at:at + count * 512])

    def write(self, p, sector, blob):
        self.wrote = True
        fea.floor_emmc.write(p, sector, blob)
        data, at = self._place(sector, len(blob) // 512)
        data[at:at + len(blob)] = blob

    def manifest(self, p, obj):
        """fm.write()'s answer."""
        self.wrote = True
        manifest = fm.write(p, fea.floor_emmc, obj)
        data, at = self._place(fm.SECTOR, fm.SECTORS)
        data[at:at + fm.SIZE] = fm.pack(manifest)
        return manifest

    def ram(self, p):
        """The RAM copies (of Focus View, of the chain icons) as they are after the writes: a screen that opened meanwhile has
        read the card as it was before them."""
        if self.wrote:
            _, *self.copies = fea.floor_emmc.read_many(p, [(fm.SECTOR, 1)], ram=self.RAM)
        return self.copies


def look(inp, record_path):
    import bg_store
    rec = load_record(record_path)
    slots_a, slots_b, mode, table = look_bytes(inp, rec)
    nam_tab, icon_tab, nam_slots, caps = capture_slots(inp, rec)
    p = connect()
    icons_ram = listed = None
    blocks, bmiss = None, []
    try:
        card = LookedAt(p)
        hdr = card.read(p, fea.STORE, fea.HDR_SECTORS)
        # (the record's hash, of this header or of it with the NAM ids' map entries cleared: a look cut off between saving
        # the record and writing the header below)
        sha = rec["pictures_sha"]
        if hdr[:4] != fea.MAGIC or not (fm.matches(hdr, sha) or fm.matches(clear_nam_maps(hdr), sha)) \
                or hdr[bg_store.BG_HDR:bg_store.BG_HDR + 4] != bg_store.MAGIC \
                or struct.unpack_from("<H", hdr, bg_store.BG_HDR + 4)[0] != len(rec["scenes"]):
            raise Stop(4, "The pictures on the Floor are not the ones last sent from here: Send to Floor again.")
        if nam_tab is not None and any(v != 0xFFFF and v >= struct.unpack_from("<H", hdr, 6)[0]
                                       for v in struct.unpack("<128H", nam_tab)):
            # (Focus View does not check a slot's picture index: a record that names one past the store is not this store's)
            raise Stop(4, "This PC's record names a capture picture the Floor's store does not have: Send to Floor again.")
        if nam_tab is not None and nam_tab == hdr[SLOTS:SLOTS + 256]:
            nam_tab = None                              # the slots stay as they are
        if nam_tab is not None and not struct.unpack_from("<H", hdr, SLOTS - 8)[0]:     # no NAM table in this store
            if nam_tab != bytes([0xFF]) * 256:
                raise Stop(4, "The pictures on the Floor have no capture pictures: Send to Floor again.")
            nam_tab = None
        new = clear_nam_maps(patched_header(hdr, slots_a, slots_b, mode, nam_tab))
        blt, bmiss = block_bytes(inp, rec, hdr)
        if blt is not None and not firmware_has_blocks(p):
            blt, blocks = None, "no-firmware"            # (nothing of it written: this firmware has no block table)
        changed = [s for s in range(fea.HDR_SECTORS) if new[s * 512:(s + 1) * 512] != hdr[s * 512:(s + 1) * 512]]
        emmc = []
        # Order: every eMMC write first (icon header, picture header, scene table), then the manifest and RECORD, and the
        # RAM copies last. A look cut off in its RAM writes (a lost USB link) leaves a manifest that names the slots the
        # headers have, and the next look finishes the RAM copies. (Between the header and the manifest writes a cut
        # still leaves the manifest one look behind until the next look: two eMMC writes apart.)
        icons = _look_icons_emmc(p, card, icon_tab, rec, emmc, inp.get("nam_kinds"))
        manifest = None
        if new[:SLOTS] != hdr[:SLOTS]:                  # set A's map cleared at the NAM ids: the pictures hash changes.
            sha = fm.pictures_sha(new)                  # The manifest and RECORD take it before the header is written
            state, old, _ = fm.parse(fm.read(p, card))     # (the check above takes the header either way)
            if state == "ok" and old["pictures_sha"] != sha and fm.matches(hdr, old["pictures_sha"]):
                manifest = card.manifest(p, dict(old, pictures_sha=sha))
                emmc.append("manifest")
            rec["pictures_sha"] = sha
            save_record(record_path, rec)
        if changed:                                     # only the sectors that changed (header sectors 3, 4-5, 9-10)
            lo, hi = changed[0], changed[-1] + 1
            card.write(p, fea.STORE + lo, new[lo * 512:hi * 512])
            emmc.append(f"header sectors {lo}..{hi - 1}")
        if blt is not None:
            if (block_look.parse(card.read(p, block_look.BL_SEC, block_look.BL_SECS)) or {}) != block_look.parse(blt):
                card.write(p, block_look.BL_SEC, blt)
                emmc.append("block table")
            blocks = "saved"
        cur = card.read(p, bg_store.STORED_SEC, 2)
        if cur != table:
            card.write(p, bg_store.STORED_SEC, table)
            emmc.append("scene table")
        if nam_slots is not None and nam_slots != rec["captures"]["slots"]:
            rec["captures"]["slots"] = nam_slots
            rec["nam"] = {k: v["picture"] for k, v in nam_slots.items() if v["picture"]}   # (the record's file names: as sent)
            old = fm.read(p, card)
            if fm.parse(old)[0] != "foreign":
                manifest = card.manifest(p, fm.build(rec, rec.get("packs") or {}, index=fm.index_kept(old, new)))
                emmc.append("manifest")
                rec["packs"] = dict(manifest["packs"], names=manifest["names"], by=manifest["by"])
            save_record(record_path, rec)
        copies, icon_copy = card.ram(p)
        if icons is not None:
            icons_ram = _look_icons_ram(p, *icons, icon_copy, icon_tab)
        ram_hdr, ram_stb, ram_blt = ram_copies(copies)
        if blt is not None and ram_blt is not None:     # (the block table's copy: only where the firmware put one)
            for addr, blob in blt_writes(ram_blt, blt):
                p.write_bulk(addr, blob) if len(blob) >= 32 else p.write(addr, blob)
            blocks = "live"
        if ram_hdr is None:
            ram = "next-open"                           # Focus View reads the new header when it first opens
        elif clear_nam_maps(ram_hdr)[:SLOTS] != new[:SLOTS] or ram_hdr[bg_store.BG_HDR:bg_store.BG_HDR + 12] != hdr[bg_store.BG_HDR:bg_store.BG_HDR + 12]:
            ram = "restart"                             # the Floor still shows an older store: a restart reads this one
        else:
            # (the capture slot table whenever the file lists the slots, not only when the eMMC's changed: a look cut
            # off after its eMMC write left the RAM copy behind, and the next look must finish it)
            writes = ram_writes(ram_hdr, ram_stb, new, table, slots_b is not None,
                                nam_slots is not None and bool(struct.unpack_from("<H", hdr, SLOTS - 8)[0]))
            for addr, blob in writes:
                if len(blob) >= 32:
                    p.write_bulk(addr, blob)
                else:
                    p.write(addr, blob)
            ram = "live" if ram_stb is not None else "live-no-table"
        if icons is not None and inp.get("nam_kinds"):
            listed = list_again(p, icons[0])
    finally:
        p.close()
    text = {"live": "On the Floor now: Focus View shows it when it next draws (another block, or Home twice).",
            "live-no-table": "On the Floor now (per-preset backgrounds after a restart): Focus View shows it when it next draws.",
            "next-open": "Saved on the Floor: it shows when Focus View opens.",
            "restart": "Saved on the Floor: restart it to see the new look."}[ram]
    if caps:
        text += f" Not on the Floor yet, so those slots show what they did: {', '.join(caps)}. Send to Floor first for them."
    if blocks == "no-firmware":
        text += " Block looks are not on the Floor: its firmware can't show a look for one block."
    say("look", text, ram=ram, emmc=emmc, mode=mode, icons_ram=icons_ram, list_ram=listed, manifest=manifest, missing_captures=caps,
        blocks=blocks, missing_pictures=bmiss,
        slots={k: v["ident"] or v["picture"] for k, v in (nam_slots or {}).items()} if nam_slots is not None else None,
        kinds=kinds_said(inp.get("nam_kinds")) if icons is not None else None)


def _look_icons_emmc(p, card, icon_tab, rec, emmc, kinds=None):
    """The icon store header on the eMMC (its sectors 0..4) as icons_target makes it (every look): no picture at the NAM
    blocks' preset ids in its map, and, when the file lists capture slots, their table (icon_tab, 1920; a slot with no
    icon holds 0xffff), without the old fill, and the kinds the file lists (2176); map, table and kinds in one write. -> (the header's first 5 sectors as written,
    as they were), for _look_icons_ram; None when the Floor has no icon store and the file changes no slot."""
    ihdr = card.read(p, fea.ICON_STORE, 5)
    if icon_tab is not None:
        cap = rec["captures"]
        if ihdr[:4] != b"HXPI" or struct.unpack_from("<H", ihdr, 12)[0] != cap.get("icon_pictures"):
            raise Stop(4, "The chain icons on the Floor are not the ones last sent from here: Send to Floor again.")
        if any(v != 0xFFFF and v >= cap["icon_pictures"] for v in struct.unpack("<128H", icon_tab)):
            raise Stop(4, "This PC's record names a chain icon the Floor's store does not have: Send to Floor again.")
    elif ihdr[:4] != b"HXPI":
        return None
    new = icons_target(ihdr, icon_tab, kinds)
    changed = [s for s in range(5) if new[s * 512:(s + 1) * 512] != ihdr[s * 512:(s + 1) * 512]]
    if changed:
        lo, hi = changed[0], changed[-1] + 1
        card.write(p, fea.ICON_STORE + lo, bytes(new[lo * 512:hi * 512]))
        emmc.append(f"icon header sectors {lo}..{hi - 1}")
    return new, ihdr


def _look_icons_ram(p, new, ihdr, ram, icon_tab=None):
    """The RAM copy of the icon store header (icon_ram_writes: its capture slot table, then its map entries at the NAM
    ids), when the chain icons have loaded this store (ram: as it is now; else they read the new one at their first paint). -> "live",
    "next-open", "restart" or "same"."""
    same = new == ihdr                          # (also when the eMMC had the table already: a look cut off after its eMMC
                                                # write left the RAM copy behind, and this look finishes it)
    if ram[:4] != b"HXPI":
        return "same" if same else "next-open"
    if clear_icon_nam_map(ram)[:ICON_SLOTS] != new[:ICON_SLOTS]:
        return "same" if same else "restart"
    writes = icon_ram_writes(ram, ihdr, None if icon_tab is None else new[ICON_SLOTS:ICON_SLOTS + 256])
    for addr, blob in writes:
        if len(blob) >= 32:
            p.write_bulk(addr, blob)
        else:
            p.write(addr, blob)
    return "live" if writes or not same else "same"


# ---- the live look: on the Floor at once, saved just after (hx-edit-unbound docs/LIVE_LOOK.md) -------------------------

LIVE_GAP = 2.0          # s between two peek windows of a state read or a save: HX Edit's replies wait behind one at a time
SAVE_QUIET = 5.0        # a save starts this long after the last change (people try backgrounds for a while) ...
SAVE_LATEST = 30.0      # ... and at the latest this long after the first change not saved: past it, a save is no longer
                        # put off by a change (quit, a send window's hand-over and "save" save at once; a closed HX Edit
                        # leaves it to the launcher's close, which applies the look over USB)
PIPE_CHECK = 0.5        # s between two looks for the bridge's pipe while nothing is asked (gone: HX Edit closed, or lost the Floor)
LIVE_HOLD = 2.0         # s the bridge stream stays open after a change, so the next quick one needs no new stream (--hold)
BLT_RECHECK = 10.0      # s between two reads (one peek window) for a block table Focus View has not put in RAM yet, while a
                        # block look not on the card waits for it (Live.watch_blocks: on a change, or while idle)

# The paint after a change (--paint; docs/LIVE_LOOK.md section 9). A RAM write never repaints: Focus View draws in the home
# view's paint, which the render task runs when woken. 0x2808a060(a, b) is the stock's request: under the request lock
# 0x281752f4 it ORs a into the home layer's request byte 0x28175304 and b into the other layer's 0x281752f0, unlocks, and
# gives the render task's semaphore 0x281752e8. It only posts: the render task holds that lock just to read and clear the
# bytes, and paints after it let go of it, so the call never waits on a paint; one asked mid-paint makes one more.
#   "layer": 0x2808a061(1, 0), as the stock's keys and Look A ask (look_panel.c REPAINT). The poke's call sets only r0
#            (r1 is left over), so a 12-byte stub at PAINT_STUB sets both: movs r0, #1; movs r1, #0; ldr r3, =REPAINT;
#            bx r3. The stub goes in by single-byte pokes before the state read, whose first window (0x29F00000 on)
#            checks it, so nothing is called that was not seen there.
#   "all":   0x2808a0ad() (INVALIDATE_ALL: both layers' bytes), called straight: nothing of ours runs. The full repaint
#            tried from the button task on 2026-11-16 (rt_inval.s).
PAINT_STUB = 0x29F02400         # free SDRAM: not floor_emmc's stubs / results (0x29F02000..0x29F020C4), not patch_atomic's
                                # 0x29F02100, not BUF (0x29F20000..), far below Look A (0x29F60000..0x29FA0000)
REPAINT = 0x2808A061
INVALIDATE_ALL = 0x2808A0AD
PAINT_CODE = struct.pack("<4HI", 0x2001, 0x2100, 0x4B00, 0x4718, REPAINT)
PAINTS = ("off", "layer", "all")


def paint(p, how):
    """Ask for a paint (how: "layer" or "all"; see PAINT_STUB). "layer" needs the stub checked in place (paint_stub)."""
    if how == "all":
        p.call(INVALIDATE_ALL)
    elif how == "layer":
        p.call(PAINT_STUB)


def paint_stub(p):
    """Put the "layer" stub in by single-byte pokes (they work without the fast transfer, and after a restart)."""
    p.write(PAINT_STUB, PAINT_CODE)


def paint_once(how):
    """floor_look.py paint: one paint asked and nothing else (the first try on a Floor). For "layer" the stub goes in
    and one peek window shows it before the call."""
    import floor_peek
    if how not in ("layer", "all"):
        raise Stop(1, "paint takes --paint layer or --paint all", why="error")
    p = connect(bulk=False)
    try:
        fea.floor_poke.reject_lt_write(p, "painting the Floor")
        if how == "layer":
            paint_stub(p)
            pk = floor_peek.Peek(p.ctl)
            try:
                w = pk.window(0x29F00000)
            finally:
                pk.close()
            if bytes(w[PAINT_STUB - 0x29F00000:PAINT_STUB - 0x29F00000 + len(PAINT_CODE)]) != PAINT_CODE:
                raise Stop(1, "The paint stub did not arrive (a build without the poke?): nothing called.", why="error")
        t0 = time.monotonic()
        paint(p, how)
        say("painted", "A paint was asked: the Floor's screen should redraw now.", how=how,
            ms=round((time.monotonic() - t0) * 1000))
    finally:
        p.close()
ICON_SECTORS = 5        # the icon store header's sectors a look reads and changes (its capture slot table ends at byte 2176)


class LiveState:
    """The Floor's look as the live look knows it: the eMMC copies (the picture store header, the icon store header's first
    ICON_SECTORS sectors, the scene table, the manifest) and the RAM copies Focus View and the chain icons draw from. Read
    once (read_state) and kept in step by every write since, so a change needs no reads.
    ram / icons_ram: "live" (the RAM copy is this store's: a change goes there at once), "next-open" (not read since the
    Floor started: it reads the eMMC when it first draws), "restart" (it holds an older store: only a restart shows this
    one); icons_ram None: no icon store. bulk: the fast transfer is on (enabled by the read; gone at a restart).
    waiting: the latest change not saved to the eMMC yet (live_plan's plan), with first / last (time.monotonic) of the
    changes it holds."""

    def __init__(self, emmc_hdr, emmc_icons, emmc_stb, manifest, ram_hdr, ram_stb, icon_ram, ram, icons_ram, bulk=False):
        self.emmc_hdr, self.emmc_icons, self.emmc_stb, self.manifest = emmc_hdr, emmc_icons, emmc_stb, manifest
        self.ram_hdr, self.ram_stb, self.icon_ram = ram_hdr, ram_stb, icon_ram
        self.ram, self.icons_ram, self.bulk = ram, icons_ram, bulk
        self.waiting, self.first, self.last = None, None, None
        self.paint_ok = False           # the paint stub was seen in place by this state's read ("layer")
        self.emmc_blt = None            # the block table's sectors on the card, as read (BLT_SIZE bytes)
        self.ram_blt = None             # its RAM copy (None: the firmware has none there, or has not read it yet)
        self.blt_fw = None              # the firmware has the block table: True / False, None not known yet (asked
                                        # only when a look has block looks: firmware_has_blocks)

    def summary(self):
        return {"ram": self.ram, "icons_ram": self.icons_ram, "bulk": self.bulk, "waiting": self.waiting is not None,
                "blocks": self.blt_fw}


def _pause(p, seconds):
    """A gap between two peek windows: the link keeps being read meanwhile (heartbeats; through the bridge, the pipe)."""
    if seconds <= 0:
        return
    idle = getattr(getattr(p.ctl, "ed", None), "idle", None)
    idle(seconds) if idle else time.sleep(seconds)


def _ram_kind(ram, emmc, sections, clear):
    """"next-open" (no RAM copy yet), "restart" (a copy of another store: sections [(lo, hi)] differ) or "live". Both
    compared as clear (clear_nam_maps or clear_icon_nam_map) leaves them: a look's change to the NAM ids' map entries
    is not another store."""
    if ram is None:
        return "next-open"
    ram, emmc = clear(ram), clear(emmc)
    return "restart" if any(ram[lo:hi] != emmc[lo:hi] for lo, hi in sections) else "live"


def read_state(p, seen=None):
    """The Floor's look state (LiveState), from one peek window: the eMMC (read_many: the picture store header, the icon store
    header's first sectors, and the 16 sectors from the manifest to the scene table), Focus View's RAM copies (the header
    and the tables) and the chain icons'. With the developer file, the fast transfer is enabled too (the save needs it). seen: as
    read_many's (the first window's other bytes: the paint stub's check)."""
    import bg_store
    hdr, icons, tail, ram_copy, icon_copy = fea.floor_emmc.read_many(p, [(fea.STORE, fea.HDR_SECTORS), (fea.ICON_STORE, ICON_SECTORS),
                                                     (fm.SECTOR, 16)], seen=seen, ram=[RAM_COPIES, (ICON_RAM, ICON_SLOTS + 256)])
    if hdr[:4] != fea.MAGIC or hdr[bg_store.BG_HDR:bg_store.BG_HDR + 4] != bg_store.MAGIC:
        raise Stop(4, "No pictures for live looks on the Floor yet: Update your Floor first.", why="no-store")
    stb = tail[(bg_store.STORED_SEC - fm.SECTOR) * 512:][:1024]
    blt = tail[(block_look.BL_SEC - fm.SECTOR) * 512:][:BLT_SIZE]
    manifest = tail[:fm.SIZE]
    ram_hdr, ram_stb, ram_blt = ram_copies(ram_copy)
    ram = _ram_kind(ram_hdr, hdr, [(0, SLOTS), (bg_store.BG_HDR, bg_store.BG_HDR + 12)], clear_nam_maps)
    icon_ram, icons_ram = None, None
    if icons[:4] == b"HXPI":
        icon_ram = icon_copy if icon_copy[:4] == b"HXPI" else None
        icons_ram = _ram_kind(icon_ram, icons, [(0, ICON_SLOTS)], clear_icon_nam_map)
    bulk = bool(getattr(p, "bulk", False))
    if not bulk:
        try:
            p.enable_bulk()
            bulk = True
        except hx_link.BridgeError:
            raise
        except (Exception, SystemExit):         # noqa: BLE001  (the save says so; a change can still go live)
            bulk = False
    st = LiveState(hdr, icons, stb, manifest, ram_hdr, ram_stb, icon_ram, ram, icons_ram, bulk)
    st.emmc_blt, st.ram_blt = blt, ram_blt
    st.blt_fw = True if ram_blt is not None else None
    return st


def live_plan(inp, rec, st, saved=None):
    """What the file's look changes against the state, with no reads: {"ram": [(address, bytes)] for the RAM copies that
    are this store's ("live"), "emmc": [(what, sector, bytes)] for the save, "hdr" / "icons" / "stb": the eMMC copies
    after the save, "slots": the record's new capture slots (None: unchanged), "caps": the capture pictures not on the
    Floor (those slots keep what they show), "mode"}. Stop 3 when a scene is not on the Floor (nothing written), Stop 4
    when the Floor's store is not the recorded one.
    saved (CONTRACT 6, look sync: hx-edit-unbound docs/LIVE_LOOK.md section 11): a second look, the one the card must
    hold. inp is then the look shown: the RAM copies follow inp, the save (emmc, hdr / icons / stb, slots) follows saved,
    so a preset's look not saved in HX Edit (a draft) shows on the Floor at once and never reaches its card. "draft":
    the two differ; "shown": inp's header, scene table and chain icon table (_catch_up puts them in a RAM copy read
    late). None: one look, shown and saved alike, as before."""
    shown = _target(inp, rec, st)
    kept = shown
    if saved is not None:
        before, fea.STORE_INPUT = fea.STORE_INPUT, saved     # (the file's own NAM block id and slots, as a look of its own)
        try:
            kept = _target(saved, rec, st)
        finally:
            fea.STORE_INPUT = before
    hdr, icons = st.emmc_hdr, st.emmc_icons
    emmc = []
    if kept["icons"] is not None and kept["icons"] != icons:      # (map and slot table in one span: icons_target)
        changed = [s for s in range(ICON_SECTORS) if kept["icons"][s * 512:(s + 1) * 512] != icons[s * 512:(s + 1) * 512]]
        lo, hi = changed[0], changed[-1] + 1
        emmc.append(("icon header", fea.ICON_STORE + lo, kept["icons"][lo * 512:hi * 512]))
        icons = kept["icons"]
    new = kept["hdr"]
    changed = [s for s in range(fea.HDR_SECTORS) if new[s * 512:(s + 1) * 512] != hdr[s * 512:(s + 1) * 512]]
    if changed:
        lo, hi = changed[0], changed[-1] + 1
        emmc.append(("header", fea.STORE + lo, new[lo * 512:hi * 512]))
    blt = kept["blt"] if st.blt_fw else None           # (a firmware without the block table: none of it written)
    if blt is not None and (block_look.parse(st.emmc_blt) or {}) != block_look.parse(blt):    # (no table = an empty one)
        emmc.append(("block table", block_look.BL_SEC, blt))
    if st.emmc_stb != kept["table"]:
        import bg_store
        emmc.append(("scene table", bg_store.STORED_SEC, kept["table"]))
    nam_slots = kept["nam_slots"]
    slots = nam_slots if nam_slots is not None and nam_slots != rec["captures"]["slots"] else None
    ram = _ram_plan(shown, st)
    draft = any(shown[k] != kept[k] for k in ("hdr", "table", "icon_tab", "kinds") + (("blt",) if st.blt_fw else ()))
    blocks = None
    if shown["blt"] is not None or kept["blt"] is not None:
        blocks = "no-firmware" if not st.blt_fw else "live" if st.ram_blt is not None else "next-open"
    return {"ram": ram, "emmc": emmc, "hdr": new, "icons": icons, "stb": kept["table"], "slots": slots,
            "caps": shown["caps"], "mode": shown["mode"], "nam_slots": shown["nam_slots"], "draft": draft,
            "blt": blt, "blocks": blocks, "bmiss": shown["bmiss"], "kinds": kept["kinds"],
            "shown": {"hdr": shown["hdr"], "stb": shown["table"], "icon_tab": shown["icon_tab"], "icons": shown["icons"],
                      "nam_slots": shown["nam_slots"], "blt": shown["blt"] if st.blt_fw else None}}


def _target(inp, rec, st):
    """One look's bytes against the state: {"hdr": the picture store header it makes (from the eMMC copy), "table": its
    scene table, "icon_tab": its chain icon slot table (None: unchanged), "icons": the icon header's first sectors it
    makes (icons_target; None: no icon store), "nam_slots", "caps", "mode", "set_b",
    "has_nam"}. The checks (Stop 3 / 4) as live_plan's."""
    import bg_store
    slots_a, slots_b, mode, table = look_bytes(inp, rec)
    nam_tab, icon_tab, nam_slots, caps = capture_slots(inp, rec)
    hdr = st.emmc_hdr
    sha = rec["pictures_sha"]                           # (either hash, as look's check: live_save saves the record first)
    if not (fm.matches(hdr, sha) or fm.matches(clear_nam_maps(hdr), sha)) or struct.unpack_from("<H", hdr, bg_store.BG_HDR + 4)[0] != len(rec["scenes"]):
        raise Stop(4, "The pictures on the Floor are not the ones last sent from here: Send to Floor again.")
    has_nam = bool(struct.unpack_from("<H", hdr, SLOTS - 8)[0])
    if nam_tab is not None and any(v != 0xFFFF and v >= struct.unpack_from("<H", hdr, 6)[0]
                                   for v in struct.unpack("<128H", nam_tab)):
        raise Stop(4, "This PC's record names a capture picture the Floor's store does not have: Send to Floor again.")
    if nam_tab is not None and not has_nam:
        if nam_tab != bytes([0xFF]) * 256:
            raise Stop(4, "The pictures on the Floor have no capture pictures: Send to Floor again.")
        nam_tab = None
    new = clear_nam_maps(patched_header(hdr, slots_a, slots_b, mode, nam_tab))
    blt, bmiss = block_bytes(inp, rec, hdr)
    icons = st.emmc_icons
    if icon_tab is not None:
        cap = rec["captures"]
        if icons[:4] != b"HXPI" or struct.unpack_from("<H", icons, 12)[0] != cap.get("icon_pictures"):
            raise Stop(4, "The chain icons on the Floor are not the ones last sent from here: Send to Floor again.")
        if any(v != 0xFFFF and v >= cap["icon_pictures"] for v in struct.unpack("<128H", icon_tab)):
            raise Stop(4, "This PC's record names a chain icon the Floor's store does not have: Send to Floor again.")
    return {"hdr": new, "table": table, "icon_tab": icon_tab,
            "icons": icons_target(icons, icon_tab, inp.get("nam_kinds")) if icons[:4] == b"HXPI" else None,
            "kinds": kinds_said(inp.get("nam_kinds")) if icons[:4] == b"HXPI" else None,
            "nam_slots": nam_slots, "caps": caps, "mode": mode,
            "set_b": slots_b is not None, "has_nam": has_nam, "blt": blt, "bmiss": bmiss}


def _ram_plan(look, st):
    """The RAM writes that make the RAM copies that are this store's ("live") show one look (_target's), against what the
    state says they hold now. With the fast transfer, a run a region (_bulk_runs)."""
    import bg_store
    new, table, icon_tab = look["hdr"], look["table"], look["icon_tab"]
    ram = []
    if st.ram == "live":
        ram += ram_writes(st.ram_hdr, st.ram_stb, new, table, look["set_b"], look["nam_slots"] is not None and look["has_nam"])
    icon_ram = []
    if look["icons"] is not None and st.icons_ram == "live":
        tab = None if icon_tab is None else look["icons"][ICON_SLOTS:ICON_SLOTS + 256]
        icon_ram = icon_ram_writes(st.icon_ram, st.emmc_icons, tab)
    if st.bulk:
        n = struct.unpack_from("<H", new, 18)[0]
        ram = _bulk_runs(ram, [(HDR + SLOTS, new[SLOTS:SLOTS + 256]), (HDR + BG_MODE, new[BG_MODE:BG_MODE + 2]),
                               (HDR + BG_SLOTS, new[BG_SLOTS:BG_SLOTS + n]),
                               (HDR + bg_store.SETB_SLOT, new[bg_store.SETB_SLOT:bg_store.SETB_SLOT + n]),
                               (STB + 4, table[4:8 + FULL_N])])
    if st.bulk and icon_ram:
        k = sum(1 for a, _ in icon_ram if a >= ICON_RAM + ICON_SLOTS)      # (the slot table's runs, then the map's)
        icon_ram = _bulk_runs(icon_ram[:k], [(ICON_RAM + ICON_SLOTS, _ram_icon_tab(st.icon_ram, icon_ram[:k]))]) + icon_ram[k:]
    ram += icon_ram
    if look["blt"] is not None and st.blt_fw and st.ram_blt is not None:
        ram += blt_writes(st.ram_blt, look["blt"], st.bulk)     # (last, in their own order: blt_writes)
    return ram


def _ram_icon_tab(ram, runs):
    """The chain icons' RAM slot table after the runs [(address, bytes)] in it."""
    tab = bytearray(ram[ICON_SLOTS:ICON_SLOTS + 256])
    for a, b in runs:
        tab[a - ICON_RAM - ICON_SLOTS:a - ICON_RAM - ICON_SLOTS + len(b)] = b
    return bytes(tab)


def _bulk_runs(runs, regions):
    """With the fast transfer, 32 bytes up to BULK_CHUNK are one request after the pointer's three, so the runs that fall in
    one region [(address, the region's bytes as they must become)] go as one write: from the first changed byte to the
    last, the bytes between them the region's own (unchanged ones as they are), at least 32 bytes where the region has
    them. A category's scene changes up to a few hundred slot bytes in a dozen runs (about 300 requests byte by byte):
    this way 4 or 5. Every region is one of the look's (ram_writes' spans), so nothing outside them is written, Look A's
    rows word included. Runs in no region stay as they are."""
    out, used = [], set()
    for lo, image in regions:
        hi = lo + len(image)
        mine = [k for k, (a, b) in enumerate(runs) if lo <= a and a + len(b) <= hi]
        if not mine:
            continue
        used.update(mine)
        first = min(runs[k][0] for k in mine)
        last = max(runs[k][0] + len(runs[k][1]) for k in mine)
        if last - first < 32 and hi - lo >= 32:
            last = min(hi, first + 32)
            first = last - 32
        assert not (first <= HDR + LOOK_A_ROWS_AT < last)
        out.append((first, bytes(image[first - lo:last - lo])))
    return sorted(out + [r for k, r in enumerate(runs) if k not in used])


def requests_for(writes):
    """The poke requests [(address, bytes)] take: the pointer (3) and a byte a request, or BULK_CHUNK a request in bulk."""
    return sum(3 + (len(b) if len(b) < 32 else -(-len(b) // fea.floor_poke.BULK_CHUNK)) for _, b in writes)


def live_write(p, st, plan):
    """The plan's RAM writes, now, and the state's RAM copies after them. -> (writes, bytes, requests)."""
    for addr, blob in plan["ram"]:
        if len(blob) >= 32 and st.bulk:
            p.write_bulk(addr, blob)
        else:
            p.write(addr, blob)
        for base, copy in ((HDR, "ram_hdr"), (STB, "ram_stb"), (BLT, "ram_blt"), (ICON_RAM, "icon_ram")):
            have = getattr(st, copy)
            if have is not None and base <= addr and addr + len(blob) <= base + len(have):
                fresh = bytearray(have)
                fresh[addr - base:addr - base + len(blob)] = blob
                setattr(st, copy, bytes(fresh))
    writes = plan["ram"]
    return len(writes), sum(len(b) for _, b in writes), \
        requests_for(writes) if st.bulk else sum(3 + len(b) for _, b in writes)


def live_save(p, st, record_path, rec, between=None, commit=None, gap=None):
    """The change waiting (st.waiting) to the eMMC: its header, icon header and scene table sectors and, when a capture
    slot changed, the manifest, all with write_many (two peek windows); the record after them. Then, when a RAM copy was
    not read yet ("next-open"), one window to see whether it was read meanwhile (Focus View opened on the Floor between
    the change and the save: it read the eMMC before the save), and if so the change goes there too. between, commit:
    write_many's (the live look's changes meanwhile); gap(): the pause between its two windows (default LIVE_GAP).
    A change meanwhile that replaced st.waiting stays waiting (Live.save plans it again against the eMMC as saved).
    -> the "saved" event's data."""
    plan = st.waiting
    if plan is None:
        return None
    if not st.bulk:
        raise Stop(1, "Saving the look on the Floor needs the fast transfer, which this firmware did not take.",
                   why="no-developer-file", unsaved=True)
    spans, what = [(sector, blob) for _, sector, blob in plan["emmc"]], [w for w, _, _ in plan["emmc"]]
    manifest = None
    if plan["hdr"][:SLOTS] != st.emmc_hdr[:SLOTS]:      # set A's map cleared at the NAM ids: a new pictures hash, which
        sha = fm.pictures_sha(plan["hdr"])              # RECORD takes before the header is written (as look's)
        rec["pictures_sha"] = sha
        save_record(record_path, rec)
        state, old, _ = fm.parse(st.manifest)
        if plan["slots"] is None and state == "ok" and old["pictures_sha"] != sha and fm.matches(st.emmc_hdr, old["pictures_sha"]):
            manifest = dict(old, pictures_sha=sha)
            spans.append((fm.SECTOR, fm.pack(manifest)))
            what.append("manifest")
    if plan["slots"] is not None:
        rec["captures"]["slots"] = plan["slots"]
        rec["nam"] = {k: v["picture"] for k, v in plan["slots"].items() if v["picture"]}
        if fm.parse(st.manifest)[0] != "foreign":
            manifest = fm.build(rec, rec.get("packs") or {}, index=fm.index_kept(st.manifest, st.emmc_hdr))
            spans.append((fm.SECTOR, fm.pack(manifest)))
            what.append("manifest")
    if spans:
        try:
            fea.floor_emmc.write_many(p, spans, saved_as(st, spans), pause=gap or (lambda: _pause(p, LIVE_GAP)),
                                      between=between, commit=commit)
        except fea.floor_emmc.WriteFailed as e:
            e.names = ([what[k] for k in e.written], [what[k] for k in e.not_written])
            raise
    kinds = slice(ICON_KINDS, ICON_KINDS + 128)
    relist = plan["icons"][kinds] != st.emmc_icons[kinds]
    st.emmc_hdr, st.emmc_icons, st.emmc_stb = plan["hdr"], plan["icons"], plan["stb"]
    if plan.get("blt") is not None:
        st.emmc_blt = plan["blt"]
    if manifest is not None:
        st.manifest = fm.pack(manifest)
        rec["packs"] = dict(manifest["packs"], names=manifest["names"], by=manifest["by"])
    if plan["slots"] is not None:
        save_record(record_path, rec)
    if st.waiting is plan:
        st.waiting = st.first = st.last = None
    late = []
    if "next-open" in (st.ram, st.icons_ram) or blocks_waiting(st, (plan.get("shown") or {}).get("blt")):
        _pause(p, LIVE_GAP)
        late = _catch_up(p, st, plan)
    listed = None
    if relist:                                          # (kinds seldom change: the Floor's own check only then, a window or two)
        (gap or (lambda: _pause(p, LIVE_GAP)))()
        try:
            floor_check.start(p)
        except Exception as error:                      # noqa: BLE001  (the save is done: list_again says "restart")
            floor_check.drop(p, str(error))
        listed = list_again(p, plan["icons"])
        p.checker = None
    return {"emmc": what, "manifest": manifest, "late": late, "ram": st.ram, "icons_ram": st.icons_ram, "list_ram": listed}


def saved_as(st, spans):
    """What the save checks on the card before it writes (write_many's expect): the picture store header's first sector
    (its magic, store and pictures hash: which store it is) and every sector about to be written, as the state says the
    card holds them. The save writes whole sectors from the state, so a card written by anyone else since the read (a
    send, Apply now from another copy, a look over USB) would be overwritten with old bytes: this way it gets nothing."""
    import bg_store
    known = [(fea.STORE, st.emmc_hdr), (fea.ICON_STORE, st.emmc_icons), (bg_store.STORED_SEC, st.emmc_stb),
             (fm.SECTOR, st.manifest)] + ([(block_look.BL_SEC, st.emmc_blt)] if st.emmc_blt is not None else [])
    want = {fea.STORE: st.emmc_hdr[:512]}
    for sector, data in spans:
        for k in range(len(data) // 512):
            s = sector + k
            for base, image in known:
                if base <= s and (s - base + 1) * 512 <= len(image):
                    want[s] = image[(s - base) * 512:(s - base + 1) * 512]
                    break
            else:
                raise AssertionError(f"the state has no copy of sector {s:#x}")
    out = []
    for s in sorted(want):                      # (runs of sectors read as one)
        if out and out[-1][0] + len(out[-1][1]) // 512 == s:
            out[-1] = (out[-1][0], out[-1][1] + want[s])
        else:
            out.append((s, want[s]))
    return out


def _catch_up(p, st, plan):
    """After a save: a RAM copy that was not read at the change ("next-open") may have been read since, from the eMMC as
    it was before the save. Read it again; a copy of this store now gets the change: the look shown (plan["shown"], a
    draft included), not only the one saved. -> the copies caught up."""
    import bg_store
    import floor_peek
    out = []
    shown = plan.get("shown") or {"hdr": plan["hdr"], "stb": plan["stb"], "icon_tab": None, "icons": None,
                                  "nam_slots": plan["nam_slots"]}
    # (the block table on its own: Focus View may have read the header and not the table yet, when its first paints were
    # blocks with no model slot, so the header's state alone does not say)
    if st.ram == "next-open" or blocks_waiting(st, shown.get("blt")):
        joined = ram_join(p, st)
        if "blocks" in joined and shown.get("blt") is not None:
            live_write(p, st, {"ram": blt_writes(st.ram_blt, shown["blt"])})     # (the look shown too)
            out.append("blocks")
        if "focus" in joined:
            writes = ram_writes(st.ram_hdr, st.ram_stb, shown["hdr"], shown["stb"], shown["hdr"][bg_store.SETB_SLOT:bg_store.SETB_SLOT + 4]
                                != b"\0\0\0\0", shown["nam_slots"] is not None and bool(struct.unpack_from("<H", shown["hdr"], SLOTS - 8)[0]))
            live_write(p, st, {"ram": writes})
            out.append("focus")
    if st.icons_ram == "next-open":
        pk = floor_peek.Peek(p.ctl)
        try:
            w = pk.window(ICON_RAM)[:ICON_SLOTS + 256]
        finally:
            pk.close()
        icon_ram = w if w[:4] == b"HXPI" else None
        kind = _ram_kind(icon_ram, st.emmc_icons, [(0, ICON_SLOTS)], clear_icon_nam_map)
        if kind == "live":
            st.icon_ram, st.icons_ram = icon_ram, "live"
            tab = (shown.get("icons") or st.emmc_icons)[ICON_SLOTS:ICON_SLOTS + 256]
            live_write(p, st, {"ram": icon_ram_writes(icon_ram, st.emmc_icons, tab)})
            out.append("icons")
        st.icons_ram = kind
    return out


def blocks_waiting(st, shown_blt):
    """A look with block looks waits for Focus View's block table: the firmware has one, it is not in RAM yet (not drawn
    since the Floor started), and the look shown has one."""
    return bool(st.blt_fw) and st.ram_blt is None and shown_blt is not None


def ram_join(p, st):
    """One peek window (ram_state): Focus View's RAM copies the state has as not read yet that are there now join it; the
    header's state becomes "live" or "restart". Nothing written. -> what joined: "blocks", "focus"."""
    import bg_store
    ram_hdr, ram_stb, ram_blt = ram_state(p)
    out = []
    if st.ram_blt is None and st.blt_fw and ram_blt is not None:
        st.ram_blt = ram_blt
        out.append("blocks")
    if st.ram == "next-open":
        kind = _ram_kind(ram_hdr, st.emmc_hdr, [(0, SLOTS), (bg_store.BG_HDR, bg_store.BG_HDR + 12)], clear_nam_maps)
        if kind == "live":
            st.ram_hdr, st.ram_stb = ram_hdr, ram_stb
            out.append("focus")
        st.ram = kind
    return out


def live_connect(st):
    """A link for one burst (a change and its save are each one): connect() without the upload, the fast transfer as the
    state knows it."""
    p = connect(bulk=False)
    try:
        fea.floor_poke.reject_lt_write(p, "the live look")
    except SystemExit:
        p.close()
        raise
    p.bulk = bool(st and st.bulk)
    return p


LIVE_TEXT = {"live": "On the Floor now.",
             "next-open": "On the Floor when Focus View opens.",
             "restart": "Saved for the Floor: it shows after a restart (the Floor still holds the pictures it had before the last update)."}


LIST_AGAIN = 5, 5, 10, 10, 20, 30, 60, 120, 300  # s between two tries of the NAM list (the last one from then on)
LIST_TEXT = {"live": "The NAM list shows the captures' new kinds.", "same": "The NAM list shows the captures' kinds.",
             "next-open": "The NAM list shows the captures' new kinds when the home screen is shown.",
             "restart": "The NAM list shows the captures' new kinds after a restart."}


class Live:
    """floor_look.py live: the worker HX Edit Unbound keeps while HX Edit runs with the link bridge. Reads the Floor's look
    once (event "state"), then for each "look" asked writes the change to RAM at once (event "live") and saves it to the
    eMMC a moment later (event "saved"), several quick changes in one save. The link is held only for each read, change
    and save, so the send window and the readings can still use the bridge between them."""

    def __init__(self, store, record_path, clock=time.monotonic, paint="off", hold=None):
        self.store, self.record_path, self.clock = store, record_path, clock
        self.st = None
        self.asked = None
        self.paint = paint              # PAINTS: a paint asked after each change that wrote RAM
        self.hold = LIVE_HOLD if hold is None else hold
        self.link = None                # the bridge stream kept after a change (until hold_until), or None
        self.hold_until = None
        self.commands = None            # live()'s queue: a save takes the looks asked meanwhile (_between)
        self.deferred = []              # asks a save took off the queue that are not looks: the loop's next ones
        self.saving = None              # while a save runs: {"newer": (inp, look) of the latest change since it began,
                                        # "first" / "last": when those changes came, "forced_at": SAVE_LATEST reached}
        self.not_saving = None          # why saving stopped for this worker: a save failed for a reason a retry would
                                        # meet again (save-failed, stale-again, no-developer-file). Changes still go to
                                        # RAM, the state kept when it is still good; Apply now saves them
        self.shown_blt = None           # the last look's block table (live_plan's shown["blt"]): watch_blocks
        self.blt_checked = None         # when watch_blocks last read RAM for it (clock)
        self.relist = None              # the NAM list waits for the card's kinds ({"do": "list"}): (tries so far, when next)

    def release(self):
        """Close the stream kept after a change: before any read window, save, or the end (a send window waits for the
        worker to end), and when the hold is over."""
        p, self.link, self.hold_until = self.link, None, None
        if p is not None:
            p.close()

    def _link(self):
        if self.link is None:
            self.link = live_connect(self.st)
        return self.link

    def held(self):
        """Seconds the kept stream has left (0: release it now), or None with none kept."""
        if self.link is None:
            return None
        return max(0.0, self.hold_until - self.clock())

    def idle(self, seconds):
        """Wait with the kept stream read meanwhile (heartbeats: the Floor drops a stream nobody answers)."""
        _pause(self.link, seconds) if self.link is not None else time.sleep(seconds)

    def read(self):
        self.release()
        t0 = self.clock()
        p = live_connect(None)
        seen = None
        try:
            if self.paint == "layer":
                paint_stub(p)
                seen = {PAINT_STUB: len(PAINT_CODE)}
            self.st = read_state(p, seen=seen)
        finally:
            p.close()
        self.st.paint_ok = seen is not None and seen[PAINT_STUB] == PAINT_CODE
        say("state", "The Floor's look is read: changes go there at once.", seconds=round(self.clock() - t0, 1),
            **self.st.summary())

    def look(self, store=None, look=None, saved=None):
        """One change: the store file's look (store: this change's own file, else --input) against the state, to RAM
        now; the save waits (due()). look: the asker's name for this look (its hash), said back in "live" and in the
        "saved" that saves it, so the asker marks exactly that one applied. saved (CONTRACT 6): a second store file, the
        look the card must hold (live_plan's saved): RAM shows store's, the save writes saved's."""
        try:
            inp = store_input.load(store or self.store)
            kept = store_input.load(saved) if saved else None
        except store_input.StoreInputError as e:
            raise Stop(1, f"--input: {e}", look=look) from None
        self.asked = (inp, look, kept)
        self._look(inp, look, kept)

    def again(self):
        """The last look asked once more, as it was read then (after a stale save: the state read again)."""
        if self.asked is not None:
            self._look(*self.asked)

    def _look(self, inp, look, saved=None):
        if self.st is None:
            self.read()
        fea.STORE_INPUT = inp
        rec = load_record(self.record_path)
        self._blocks_known(inp, saved)
        try:
            if self.st.blt_fw and self.st.ram_blt is None:    # (has Focus View put its block table in RAM since?)
                self.watch_blocks(block_bytes(inp, rec, self.st.emmc_hdr)[0], again=False)
            plan = live_plan(inp, rec, self.st, saved)
        except Stop as e:
            e.extra.setdefault("look", look)
            raise
        plan["look"] = look
        self.shown_blt = plan["shown"]["blt"]
        t0 = self.clock()
        n = nbytes = requests = 0
        painted = None
        if plan["ram"]:
            p = self._link()
            try:
                n, nbytes, requests = live_write(p, self.st, plan)
                if self.paint == "all" or (self.paint == "layer" and self.st.paint_ok):
                    paint(p, self.paint)
                    painted = self.paint
                    requests += 4
            except BaseException:
                if self.saving is None:         # (a save's stream is the save's to close)
                    self.release()
                raise
            if self.hold > 0:
                self.hold_until = self.clock() + self.hold
            elif self.saving is None:           # (during a save the stream is the save's)
                self.release()
        now = self.clock()
        if self.not_saving is not None:
            # (saving is off: on the screen only, Apply now saves it. Nothing is said saved, not even a look back to
            # the saved one: after a save that failed part way the state's eMMC copies may not be what the card holds)
            self.st.waiting = self.st.first = self.st.last = None
        elif plan["emmc"] or plan["slots"] is not None:
            # (the latest look replaces the one waiting: its spans are against the eMMC as last saved, so one save
            # holds every change since)
            self.st.waiting = dict(plan, rec=rec)
            self.st.first = self.st.first or now
            self.st.last = now
        else:                                   # (back to what is saved: nothing to save)
            self.st.waiting = self.st.first = self.st.last = None
        text = LIVE_TEXT[self.st.ram]
        if plan["caps"]:
            text += f" Not on the Floor yet, so those slots show what they did: {', '.join(plan['caps'])}."
        if self.not_saving is not None:
            text += " Not saved on the Floor: Apply now saves it."
        if plan["blocks"] == "no-firmware":
            text += " Block looks are not on the Floor: its firmware can't show a look for one block."
        elif plan["blocks"] == "next-open" and self.st.ram == "live":
            text += " Block looks show when Focus View opens."
        # (draft: the look shown is not the one saved: on the screen, not on the card; the asker says so)
        say("live", text, look=look, ram=self.st.ram, icons_ram=self.st.icons_ram, writes=n, bytes=nbytes, requests=requests,
            ms=round((now - t0) * 1000), saving=self.st.waiting is not None, not_saving=self.not_saving, painted=painted,
            draft=plan["draft"], blocks=plan["blocks"], missing_pictures=plan["bmiss"],
            missing_captures=plan["caps"], mode=plan["mode"],
            slots={k: v["ident"] or v["picture"] for k, v in plan["nam_slots"].items()} if plan["nam_slots"] is not None else None,
            kinds=plan["kinds"])

    def _blocks_known(self, inp, saved):
        """Whether the firmware has the block table, asked once (the identify query) when a look first has block looks
        and the state could not tell (no "HXBL" in RAM yet). A look without them never asks."""
        if self.st.blt_fw is not None or all(x is None or (x.get("assign") or {}).get("blocks") is None for x in (inp, saved)):
            return
        p = self.link or live_connect(self.st)
        try:
            self.st.blt_fw = firmware_has_blocks(p)
        finally:
            if p is not self.link:
                p.close()

    def watch_blocks(self, shown_blt=None, again=True):
        """A block look not on the card waits for Focus View's block table (blocks_waiting): one RAM read (ram_join) at most
        every BLT_RECHECK s, on a change (shown_blt: that look's table, again False: the change then writes it) or while
        idle (the loop's tick: the last look's). Once the table is there, the last look is asked again (again()): all of
        it, a draft's block looks included, goes to RAM. No read for a firmware without the table, a table already read, or
        block looks that are the card's (Focus View reads them when it opens). -> True when the table joined the state."""
        st = self.st
        blt = self.shown_blt if shown_blt is None else shown_blt
        if st is None or not blocks_waiting(st, blt) or (block_look.parse(blt) or {}) == (block_look.parse(st.emmc_blt) or {}):
            return False
        now = self.clock()
        if self.blt_checked is not None and now - self.blt_checked < BLT_RECHECK:
            return False
        self.blt_checked = now
        p = self.link or live_connect(st)
        try:
            joined = ram_join(p, st)
        except hx_link.BridgeError:
            raise
        except Exception:                       # noqa: BLE001  (a read that failed: as not there yet, tried again later)
            return False
        finally:
            if p is not self.link:
                p.close()
        if "blocks" not in joined:
            return False
        if again:
            self.again()                        # (the last look, now with the table in RAM: says "live" again)
        return True

    def watch_list(self):
        """The NAM list was in use when its kinds came ("list_ram": "waits"): it is asked again, once each time, with
        LIST_AGAIN's pauses, until it takes them (event "list", with "list_ram") or can't without a restart. Each try
        is two check windows and some short calls, so never before a save that waits."""
        if self.relist is None or self.clock() < self.relist[1] or self.st is None or self.st.waiting is not None:
            return
        tries = self.relist[0] + 1
        p = self.link or live_connect(self.st)
        try:
            said = floor_list.again(p, self.st.emmc_icons, seconds=0) if p.bulk and floor_check.start(p) else "restart"
        except floor_list.Busy:
            self.relist = tries, self.clock() + LIST_AGAIN[min(tries, len(LIST_AGAIN)) - 1]
            return
        except hx_link.BridgeError:
            raise
        except (Exception, SystemExit) as error:        # noqa: BLE001
            sys.stderr.write(f"the NAM list waits for a restart: {error}\n")
            said = "restart"
        finally:
            p.checker = None
            if p is not self.link:
                p.close()
        self.relist = None
        say("list", LIST_TEXT[said], list_ram=said, tries=tries)

    def due(self):
        """Seconds until the waiting save is due (0: now), or None with nothing waiting."""
        if self.st is None or self.st.waiting is None:
            return None
        at = min(self.st.last + SAVE_QUIET, self.st.first + SAVE_LATEST)
        return max(0.0, at - self.clock())

    def _stop_saving(self, why, keep):
        """No more saves from this worker (see not_saving). keep: the state is still good for RAM changes (the save's
        first window showed everything as sent, so the Floor did not restart: its RAM copies are as the state says)."""
        self.not_saving = why
        if keep and self.st is not None:
            self.st.waiting = self.st.first = self.st.last = None
        else:
            self.st = None

    # ---- a change never waits for a save (docs: hx-edit-unbound LIVE_LOOK.md section 3, "A change during a save") ----
    # A save is a few steps on one stream: the buffer up, a window that checks it, the chain (the only step that writes
    # the card), a gap, a window that reads the results. Between steps the save takes the looks asked meanwhile and sends
    # each at once on its own stream (RAM and paint: never BUF). Before the chain, a change puts the save off (nothing
    # written; the newest look saves after its quiet time), unless SAVE_LATEST is reached. After the chain, the save
    # finishes, and the newest look is planned again against the eMMC as saved, to be saved next. A change waits only
    # while a window runs (one request, about 1.7 s on the Floor).

    def _between(self):
        """During a save: each look asked meanwhile, now. Anything else asked stays for the loop (deferred), and with it
        everything after it."""
        import queue
        if self.commands is None:
            return
        while not self.deferred:
            try:
                ask = self.commands.get_nowait()
            except queue.Empty:
                return
            if not ask or ask.get("do") != "look":
                self.deferred.append(ask)
                return
            try:
                self.look(ask.get("input"), ask.get("look"), ask.get("saved"))
            except Stop as e:
                say("error", str(e), code=e.code, **e.extra)
                continue
            now = self.clock()
            self.saving["newer"] = self.asked
            self.saving["first"] = self.saving["first"] or now
            self.saving["last"] = now

    def _commit(self):
        """Before the first window and just before the chain: go on unless a change came since the save began (then
        nothing is written yet, and the newest look is saved instead, later), or SAVE_LATEST is reached (then this one is
        saved anyway)."""
        self._between()
        return self.saving["newer"] is None or self.clock() >= self.saving["forced_at"]

    def _gap(self, p):
        """The gap between the save's two windows (LIVE_GAP: HX Edit's replies get their turn), with the changes asked
        meanwhile sent as they come."""
        end = time.monotonic() + LIVE_GAP
        while True:
            self._between()
            left = end - time.monotonic()
            if left <= 0:
                return
            _pause(p, min(0.02, left))

    def _replan(self, inp, look, saved, first, last):
        """The latest change of a save's time, planned again against the eMMC as just saved: what is left to save."""
        fea.STORE_INPUT = inp
        rec = load_record(self.record_path)
        try:
            plan = live_plan(inp, rec, self.st, saved)
        except Stop as e:
            e.extra.setdefault("look", look)
            self.st.waiting = self.st.first = self.st.last = None
            say("error", str(e), code=e.code, **e.extra)
            return
        plan["look"] = look
        if plan["emmc"] or plan["slots"] is not None:
            self.st.waiting, self.st.first, self.st.last = dict(plan, rec=rec), first, last
        else:
            self.st.waiting = self.st.first = self.st.last = None

    def save(self):
        if self.st is None or self.st.waiting is None:
            return
        t0 = self.clock()
        rec = self.st.waiting["rec"]
        look = self.st.waiting.get("look")
        # (the stream kept after a change, else a new one: the save's, and the changes' meanwhile; kept after it)
        p = self._link()
        self.hold_until = None
        self.saving = {"newer": None, "first": None, "last": None, "forced_at": self.st.first + SAVE_LATEST}
        done = False
        try:
            try:
                out = live_save(p, self.st, self.record_path, rec, between=self._commit, commit=self._commit,
                                gap=lambda: self._gap(p))
            except fea.floor_emmc.NotWritten as e:
                if e.why == "put-off":
                    done = True                 # (nothing written: st.waiting is the newest look, which waits for
                    return                      # its own quiet time; the oldest change still bounds it)
                if e.why in ("not-intact", "changed"):
                    self.st = None
                    # (the buffer not as sent: the fast transfer is gone, the Floor restarted since the state was read;
                    # or the card no longer holds what the state says: someone wrote it since. Nothing was written: the
                    # state is read again and the look goes on from there, once: live() says why "stale-again" after)
                    raise Stop(1, f"The Floor changed since its look was read ({e.code}): reading it again.", why="stale",
                               unsaved=True, written=[], look=look) from None
                # (a read for the check failed: nothing written, and a retry would most likely meet it again. Saving
                # stops; changes still go to RAM from the state as it is)
                self._stop_saving("save-failed", keep=True)
                raise Stop(1, f"Saving the look on the Floor failed ({e.code}). Changes still show on the Floor; Apply "
                              f"now saves them.", why="save-failed", unsaved=True, written=[], look=look,
                           not_saving=self.not_saving) from None
            except fea.floor_emmc.WriteFailed as e:
                # (some sectors written, then one failed and the rest did not run: the card holds part of the change.
                # Saving stops: nothing is tried again by itself, and no change re-reads the Floor. RAM is as the
                # state says (the buffer arrived, so the Floor did not restart): changes still go there)
                self._stop_saving("save-failed", keep=True)
                written, not_written = getattr(e, "names", (e.written, e.not_written))
                raise Stop(1, f"Saving the look on the Floor failed part way ({e.code}). Changes still show on the Floor; "
                              f"Apply now saves them.", why="save-failed", unsaved=True, written=written,
                           not_written=not_written, look=look, not_saving=self.not_saving) from None
            except SystemExit as e:
                # (the windows themselves failed: the Floor's state is not known, so the next change reads it again;
                # saving stops all the same)
                self._stop_saving("save-failed", keep=False)
                raise Stop(1, f"Saving the look on the Floor failed ({e.code}). Apply now saves it.", why="save-failed",
                           unsaved=True, look=look, not_saving=self.not_saving) from None
            except Stop as e:
                if e.extra.get("why") == "no-developer-file":
                    self._stop_saving("no-developer-file", keep=True)
                    e.extra.update(look=look, not_saving=self.not_saving)
                raise
            done = True
        finally:
            newer, self.saving = self.saving, None
            if done and self.link is not None and self.hold > 0:
                self.hold_until = self.clock() + self.hold
            else:
                self.release()
        if newer["newer"] is not None and self.st is not None:
            self._replan(*newer["newer"], newer["first"], newer["last"])
        # (saving / waiting: a newer look, asked during this save, that still waits for its own: the asker keeps
        # saying "saving" until the "saved" that names it)
        waiting = self.st.waiting if self.st is not None else None
        if out["list_ram"] in ("live", "same", "next-open"):
            self.relist = None                  # (the list has the card's kinds now: nothing to ask again)
        say("saved", "Saved on the Floor.", look=look, seconds=round(self.clock() - t0, 1), saving=waiting is not None,
            waiting=waiting.get("look") if waiting is not None else None, **out)

    def forget(self):
        self.release()
        self.st = None


def _next(w, commands, timeout):
    """The next line asked within `timeout` s (queue.Empty: none). With a stream kept, it is read meanwhile, and let go
    when its hold is over."""
    import queue
    if w.deferred:
        return w.deferred.pop(0)
    end = time.monotonic() + timeout
    while w.link is not None:
        try:
            return commands.get_nowait()
        except queue.Empty:
            pass
        left = w.held()
        if left <= 0:
            w.release()
            break
        if time.monotonic() >= end:
            raise queue.Empty
        try:
            w.idle(min(0.02, left, max(0.0, end - time.monotonic())))
        except (Exception, SystemExit):         # noqa: BLE001  (the kept stream failed: let it go; the next change
            try:                                # opens a new one, and a pipe that is gone is seen by the loop)
                w.release()
            except (Exception, SystemExit):     # noqa: BLE001
                w.link = w.hold_until = None
    return commands.get(timeout=max(0.0, end - time.monotonic()))


def live(store, record_path, commands, once=False, paint="off", hold=None):
    """The worker's loop. commands: a queue.Queue of the lines asked ({"do": "look" | "save" | "list" | "forget" | "quit"}), None
    at the end of input (as quit). Through the bridge, a pipe that is gone ends it (event "gone"). once: read, change, save
    and end (no queue)."""
    import queue
    w = Live(store, record_path, paint=paint, hold=hold)
    w.commands = commands
    if once:
        w.read()
        w.look()
        w.save()
        w.release()
        return 0
    retried = False                             # the latest look asked had its stale retry (it gets one)
    try:
        w.read()
    except Stop as e:
        say("error", str(e), code=e.code, **e.extra)
        if e.code == 4:
            return 4
    except hx_link.BridgeError as e:
        say("error", str(e), code=1, why=e.why, unsaved=False)
        return 1
    while True:
        due = w.due()
        try:
            ask = _next(w, commands, PIPE_CHECK if due is None else min(PIPE_CHECK, due))
        except queue.Empty:
            ask = {"do": "tick"}
        if CHOICE is not None and CHOICE.kind == "bridge" and not hx_link.pipe_exists(CHOICE.pipe):
            w.link = None                       # (the pipe is gone: nothing to close cleanly)
            say("gone", "The link through HX Edit is gone (HX Edit closed, or lost the Floor).", unsaved=w.due() is not None)
            return 0
        do = (ask or {"do": "quit"}).get("do")
        try:
            if do == "look":
                retried = False
                w.look(ask.get("input"), ask.get("look"), ask.get("saved"))
            elif do == "forget":
                w.forget()
                w.read()
            elif do in ("save", "quit"):
                w.save()
            elif do == "list":
                w.relist = w.relist or (0, w.clock())
            elif do == "tick":
                w.watch_blocks()
                w.watch_list()
            if do == "quit":
                w.release()
                return 0
            if w.due() == 0:
                w.save()
        except Stop as e:
            if e.extra.get("why") == "stale" and retried:
                # (stale again right after a fresh read: something keeps changing the Floor. Saving stops for this
                # worker; the next change reads the Floor once more and goes to RAM only; the asker shows Apply now)
                e.extra["why"] = "stale-again"
                e.args = ("The Floor changed again while saving the look: Apply now saves it.",)
                w._stop_saving("stale-again", keep=False)
                e.extra["not_saving"] = w.not_saving
            say("error", str(e), code=e.code, **e.extra)
            if e.extra.get("why") == "stale":
                retried = True
                try:
                    w.read()
                    w.again()
                except (Stop, hx_link.BridgeError) as again:
                    say("error", str(again), code=getattr(again, "code", 1), why=getattr(again, "why", None) or
                        getattr(again, "extra", {}).get("why"), look=(w.asked or (None, None))[1])
        except hx_link.BridgeError as e:
            say("error", str(e), code=1, why=e.why, unsaved=w.due() is not None)
            try:
                w.forget()
            except Exception:                   # noqa: BLE001  (the stream is gone with the bridge)
                w.link = None
            return 1


def _stdin_commands():
    """A queue of the JSON lines on stdin ({"do": ...}); None at the end of input. A line that is not one is skipped."""
    import queue
    import threading
    q = queue.Queue()

    def run():
        for line in sys.stdin:
            try:
                ask = json.loads(line)
            except ValueError:
                continue
            if isinstance(ask, dict):
                q.put(ask)
        q.put(None)
    threading.Thread(target=run, daemon=True).start()
    return q


class PresetSums:
    """floor_presets.py's answer beside another reader's. begin(), then end() with the window's bytes at `seen`, or alone(). What
    fails here is said in `why` and stops nothing else; only a lost bridge is the caller's too. path None: nothing is asked."""

    def __init__(self, path):
        self.path, self.code, self.count, self.why = path, None, None, ""
        self.seen = {}
        if path and os.path.exists(path):
            os.remove(path)

    def _try(self, do, *given):
        try:
            return do(*given)
        except hx_link.BridgeError:
            raise
        except (Exception, SystemExit) as e:    # noqa: BLE001
            self.why = str(e.code if isinstance(e, SystemExit) else e) or type(e).__name__

    def begin(self, p):
        """Before the sectors are read: the Floor reads its presets to below floor_presets.FREE."""
        if self.path:
            self.code = self._try(floor_presets.work_out, p)
            self.seen = floor_presets.places(self.code) if self.code else {}

    def end(self):
        if self.code:
            code, self.code = self.code, None
            if all(isinstance(there, bytes) for there in self.seen.values()):
                self._keep(self._try(floor_presets.taken, code, self.seen))
            else:
                self.why = "the window was not read"

    def alone(self, p):
        if self.path:
            self._keep(self._try(floor_presets.sums, p))

    def _keep(self, got):
        if got is not None:
            self._try(floor_presets.save, self.path, got)
            self.count = None if self.why else sum(one is not None for one in got)

    def said(self):
        return {"presets": self.count, "presets_why": self.why} if self.path else {}


def status(record_path, backfill=False, full=False, presets=None):
    """One "status" event (the shape is in docs/PICTURE_STORE.md "status --json"). The ways in, fastest first: the
    firmware's identify query (its manifest, one request); the eMMC through the poke (one peek window; also says whether
    there is a store when there is no manifest). A Floor that answers neither: firmware.artPacks false. presets: --presets' file."""
    rec, sums = None, PresetSums(presets)
    if record_path:
        try:
            rec = load_record(record_path)
        except Stop:
            rec = None
    out = {"via": None, "store": None, "pictures": None, "size": None, "backgrounds": None, "mode": None, "icons": None,
           "table": None, "focus_read": None, "matches_record": False,
           "partial": os.path.exists(partial_path(record_path)) if record_path else False,
           "manifest": None, "manifest_state": "unread", "manifest_why": "", "verified": False, "backfilled": None}
    p = connect(bulk=False)
    try:
        try:
            reply = floor_info.identify(p.ctl)
        except hx_link.BridgeError:
            raise
        except Exception:                       # noqa: BLE001  (no answer in time: as a firmware without 0x4f)
            reply = None
        out["firmware"] = dict(floor_info.firmware(reply), artPacks=False)
        if out["firmware"]["feat"] is not None and "art" not in out["firmware"]["feat"]:
            out["manifest_why"] = "this firmware has no Floor pictures (built without the DSP meter and Focus View)"
            sums.alone(p)
            return _report(out, sums)
        if out["firmware"]["identify"]:
            out["firmware"]["artPacks"] = True
            state, man, why = fm.parse(reply.get("mf"))
            out.update(via="identify", manifest_state=state, manifest_why=why)
            if state == "ok":
                _from_manifest(out, man, rec)
                if not (full or backfill):
                    sums.alone(p)
                    return _report(out, sums)
        sums.begin(p)
        try:
            try:
                hdr, ihdr, tail, *ram = fea.floor_emmc.read_many(
                    p, [(fea.STORE, fea.HDR_SECTORS), (fea.ICON_STORE, 1), (fm.SECTOR, 16)], seen=sums.seen,
                    ram=[(HDR, 8)] if full else (), **({"start": floor_presets.FREE} if presets else {}))
            finally:
                sums.end()
        except (SystemExit, fea.floor_poke.hx_ctl.HxError) as e:
            text = str(e.code if isinstance(e, SystemExit) else e)
            if isinstance(e, fea.floor_poke.hx_ctl.HxError) and not any(w in text for w in ("refused", "unexpected reply")):
                raise                           # a lost link: an error, not a firmware that cannot be read
            if backfill:
                raise Stop(1, f"Can't read the Floor's eMMC for a back-fill ({text}).", why="unsupported") from None
            if not out["firmware"]["identify"]:
                out["manifest_why"] = f"this firmware cannot be read: no identify query, and the eMMC read failed ({text})"
            return _report(out, sums)
        _from_emmc(out, rec, hdr, ihdr, tail)
        if full:
            out["focus_read"] = ram[0][:4] == fea.MAGIC          # (the store header Focus View drew from)
        if backfill:
            _backfill(p, out, rec, hdr, ihdr)
    finally:
        p.close()
    return _report(out, sums)


def scenes(record_path=None):
    """floor_look.py scenes: one "scenes" event, read only. {"card": {preset: scene}, "ram": {preset: scene} or None (Focus
    View has not read its table since the Floor started), "differ": [presets where they differ]}; preset is setlist *
    128 + preset, scene the record's name for it (its index without a record), presets with no background of their own
    left out. "blocks": the block table the same way, {"card": {preset: {block: {scene?, picture?}}} or None (no table on
    the card), "ram": ... or None (the firmware has none in RAM: not read yet, or a firmware without it), "differ"};
    block is the model's symbol (its preset id without the resources) or "slot:<n>", scene "default" for the model's own,
    picture the picture store's index."""
    import bg_store
    names = None
    if record_path:
        try:
            names = load_record(record_path).get("scenes")
        except Stop:
            names = None

    def entries(blob):
        if blob is None or blob[:4] != bg_store.STORED_MAGIC:
            return None
        n = min(struct.unpack_from("<H", blob, 4)[0], FULL_N)
        name = lambda k: names[k] if names and k < len(names) else k
        return {str(p): name(blob[8 + p]) for p in range(n) if blob[8 + p] != 0xFF}
    p = connect(bulk=False)
    try:
        # (the block table's sectors and the scene table's are next to each other: one read; on a firmware without the
        # block table its sectors are only read)
        # (and Focus View's copies of both, in the same window)
        tail, ram = fea.floor_emmc.read_many(p, [(block_look.BL_SEC, block_look.BL_SECS + 2)], ram=[RAM_COPIES])
        _, ram_stb, ram_blt = ram_copies(ram)
    finally:
        p.close()
    card, ram = entries(tail[BLT_SIZE:]), entries(ram_stb)
    differ = sorted({k for k in (card or {}) | (ram or {}) if (card or {}).get(k) != (ram or {}).get(k)}, key=int) \
        if ram is not None else []
    bcard, bram = block_entries(tail[:BLT_SIZE], names), block_entries(ram_blt, names)
    bdiffer = sorted({k for k in (bcard or {}) | (bram or {}) if (bcard or {}).get(k) != (bram or {}).get(k)}, key=int) \
        if bram is not None else []
    say("scenes", f"{len(card or {})} presets with a background of their own on the card"
        + (f", {len(differ)} shown otherwise on the screen" if differ else "")
        + (f"; block looks in {len(bcard)} presets" if bcard else "")
        + (f", {len(bdiffer)} shown otherwise" if bdiffer else ""), card=card, ram=ram, differ=differ,
        blocks={"card": bcard, "ram": bram, "differ": bdiffer})


def block_entries(blob, names=None):
    """A block table's entries for scenes: {preset: {block: {"scene"?, "picture"?}}}, or None when it is no table."""
    tab = block_look.parse(blob) if blob is not None else None
    if tab is None:
        return None
    try:
        import bg_store
        syms = bg_store.categories()[1]
    except Exception:                           # noqa: BLE001  (no HX Edit resources here: preset ids)
        syms = []
    out = {}
    for key, value in tab.items():
        stored, who = key >> 16, key & 0xFFFF
        name = f"slot:{who & 0x7FFF}" if who & block_look.NAM_WHO else syms[who] if who < len(syms) and syms[who] else str(who)
        one = {}
        scene, pic = value & 0xFF, value >> 16
        if scene == block_look.MODEL_SCENE:
            one["scene"] = "default"
        elif scene != block_look.NO_SCENE:
            one["scene"] = names[scene] if names and scene < len(names) else scene
        if pic != block_look.NO_PICTURE:
            one["picture"] = pic
        out.setdefault(str(stored), {})[name] = one
    return out


def _from_manifest(out, man, rec):
    st = man.get("store") if isinstance(man.get("store"), dict) else {}
    out.update(store=True, pictures=st.get("pictures"), size=st.get("size"), backgrounds=st.get("backgrounds"),
               icons=st.get("icons"), manifest=man, manifest_state="ok",
               matches_record=bool(rec and rec.get("pictures_sha") == man["pictures_sha"]))     # (one send wrote both)


def _from_emmc(out, rec, hdr, ihdr, tail):
    """The store's facts from its headers, and the manifest (checked against the header) from the 16 sectors at fm.SECTOR,
    the last two of which are the scene table."""
    import bg_store
    out.update(via="emmc", store=hdr[:4] == fea.MAGIC, icons=ihdr[:4] == b"HXPI", verified=True,
               table=tail[(bg_store.STORED_SEC - fm.SECTOR) * 512:][:4] == bg_store.STORED_MAGIC)
    out["firmware"]["artPacks"] = True
    out.update(pictures=None, size=None, backgrounds=None, mode=None)
    if out["store"]:
        out["pictures"], out["size"] = struct.unpack_from("<H", hdr, 6)[0], struct.unpack_from("<H", hdr, 16)[0]
        bg = hdr[bg_store.BG_HDR:bg_store.BG_HDR + 4] == bg_store.MAGIC
        out["backgrounds"] = struct.unpack_from("<H", hdr, bg_store.BG_HDR + 4)[0] if bg else 0
        out["mode"] = struct.unpack_from("<H", hdr, BG_MODE)[0] if bg else 0
    out["matches_record"] = bool(rec and out["store"] and fm.matches(hdr, rec["pictures_sha"]))
    state, man, why = fm.parse(tail[:fm.SIZE])
    state = fm.check(state, man, hdr)
    if state == "stale":
        why = "left from an older store: the pictures on the Floor are not the ones it describes"
    out.update(manifest=man if state == "ok" else None, manifest_state=state, manifest_why=why)


def _backfill(p, out, rec, hdr, ihdr):
    """A manifest for a store that has none (or a stale or damaged one). Never over something that is not a manifest."""
    if not out["store"] or out["manifest_state"] == "ok":
        return
    if out["manifest_state"] == "foreign":
        raise Stop(1, "The Floor's manifest sectors hold something else: no back-fill.", why="error")
    fea.floor_poke.reject_lt_write(p, "back-filling the Floor")
    try:
        p.enable_bulk()
    except hx_link.BridgeError:
        raise
    except (Exception, SystemExit) as e:        # noqa: BLE001
        raise Stop(1, f"A back-fill writes to the Floor and needs the fast transfer ({e}).",
                   why="no-developer-file") from None
    man = fm.write(p, fea.floor_emmc, fm.from_store(hdr, ihdr, rec))
    out.update(manifest=man, manifest_state="ok", manifest_why="", backfilled=man["backfill"])


def _report(out, sums):
    out.update(sums.said())
    if out["via"] is None:
        words = "Can't read what is on this Floor: its firmware has no Art packs (" + (out["manifest_why"] or "no answer") + ")"
    elif out["store"] is False:
        words = "no picture store"
    else:
        what = (f"{out['pictures']} pictures of {out['size']} px, {out['backgrounds']} backgrounds"
                if out["pictures"] is not None else "pictures not counted (no manifest, eMMC not read)")
        man = out["manifest"]
        words = what + (f"; manifest written {man.get('written')}" + (f" (back-filled from the {out['backfilled']})"
                                                                     if out["backfilled"] else "")
                        if man else f"; no manifest ({out['manifest_state']}: {out['manifest_why']})")
        words += ", sent from here (live looks work)" if out["matches_record"] else ", not the ones sent from here"
    say("status", words, **out)
    return out


def main(argv=None):
    global CHOICE, PACE
    CHOICE = PACE = None
    try:
        return _main(argv)
    finally:
        CHOICE = PACE = None


def duty():
    """The pace this run's writes take (hx_link.pace_duty), for its lines."""
    try:
        return hx_link.pace_duty(choose().kind, PACE)
    except hx_link.LinkSettingError as e:
        raise Stop(1, f"{e}.", why="error") from None


def _main(argv):
    global JSON_OUT, CHOICE, PACE
    a = list(sys.argv[1:] if argv is None else argv)
    JSON_OUT = "--json" in a
    a = [x for x in a if x != "--json"]
    flag = lambda f: a[a.index(f) + 1] if f in a and a.index(f) + 1 < len(a) else None
    try:
        if not a or a[0] not in ("send", "look", "status", "plan", "live", "paint", "scenes"):
            raise Stop(1, __doc__)
        how = flag("--paint") or "off"
        if how not in PAINTS:
            raise Stop(1, "--paint takes off, layer or all", why="error")
        hold = flag("--hold")
        try:
            hold = None if hold is None else float(hold)
        except ValueError:
            raise Stop(1, "--hold takes seconds", why="error") from None
        record = flag("--record")
        if a[0] != "plan":
            CHOICE = choose()
            PACE = flag("--pace")
            if "--pace" in a and PACE is None:
                raise Stop(1, "--pace takes a duty above 0 and at most 1", why="error")
            duty()
        if "--presets" in a and (flag("--presets") or "--").startswith("--"):
            raise Stop(1, "--presets takes a file", why="error")
        if a[0] == "status":
            status(record, backfill="--backfill" in a, full="--full" in a, presets=flag("--presets"))
            return 0
        if a[0] == "paint":
            paint_once(how)
            return 0
        if a[0] == "scenes":
            scenes(record)
            return 0
        if a[0] != "plan" and (not record or not flag("--input")):
            raise Stop(1, f"{a[0]} needs --input store.json and --record FILE")
        try:
            inp = store_input.load(flag("--input"))
        except store_input.StoreInputError as e:
            raise Stop(1, f"--input: {e}") from None
        fea.STORE_INPUT = inp
        if inp["models_dir"]:
            os.environ["HX_ART_DIR"] = inp["models_dir"]
        if a[0] == "plan":
            jobs, rec = plan(inp, "--no-look-a" not in a)
            say("plan", f"{len(jobs)} pieces, {sum(len(b) for _, _, b in jobs) / 1e6:.1f} MB: {rec['pictures']} pictures of "
                f"{rec['size']} px, {len(rec['scenes'])} backgrounds{', icons' if rec['icons'] else ''}",
                pieces=len(jobs), bytes=sum(len(b) for _, _, b in jobs), pictures=rec["pictures"], size=rec["size"],
                backgrounds=len(rec["scenes"]), icons=rec["icons"])
        elif a[0] == "send":
            look_a = True if "--look-a" in a else False if "--no-look-a" in a else None        # (None: as the Floor is)
            send(inp, record, look_a, full="--full" in a)
        elif a[0] == "live":
            return live(flag("--input"), record, None if "--once" in a else _stdin_commands(), once="--once" in a,
                        paint=how, hold=hold)
        else:
            look(inp, record)
        return 0
    except Stop as e:
        say("cancelled" if e.code == 2 else "error", str(e), code=e.code, **e.extra)
        return e.code
    except hx_link.BridgeError as e:            # the bridge failed during the run (HX Edit closed): a send goes on later
        say("error", str(e), code=1, why=e.why)
        return 1
    except SystemExit as e:                     # the shared tools stop with SystemExit(text) on a refused or failed step
        if isinstance(e.code, str):
            say("error", e.code, code=1)
            return 1
        raise
    except Exception as e:                      # noqa: BLE001  (a lost USB link, a read that came back wrong)
        say("error", f"{type(e).__name__}: {e}", code=1)
        return 1


if __name__ == "__main__":
    sys.exit(main())
