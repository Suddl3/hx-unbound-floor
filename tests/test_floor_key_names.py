"""NAM_KEY_SC_NAMES=1 (helix-floor/floor/key_words.py, docs/NUM_TEST3.md): "Sidechain" / "SC" on the screen instead of "Key".

The first test needs nothing. The others need the stock Floor 3.80.0 file (HX_FLOOR_HXF) and compare the builds without and with the flag:
a small pair made here, or two finished ones, HX_KEY_NAMES_PAIR=without.hxf:with.hxf (the same flags but this one).
"""
import json
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
sys.path.insert(0, str(FLOOR))
import stage_main as sm  # noqa: E402
import stage_sidechain as sc  # noqa: E402

ALL = {f"NAM_{x}": "1" for x in ("SIDECHAIN KEY_FILTERS KEY_LISTEN KEY_LISTEN_OUT KEY_STEREO KEY_TITLE KEY_PAIRS KEY_CUT_OFF KEY_NOISE KEY_COMP KEY_ENVF "
       "KEY_SWELL KEY_HORIZON KEY_ROCHESTER KEY_KINKY KEY_STUDIO KEY_SQUEEZE KEY_3BAND KEY_OPTO KEY_DELAY KEY_TRANSIENT KEY_FLANGER "
       "KEY_SWELL_DELAY DB_PACK TABLES_SDRAM").split()}
SMALL = {k: v for k, v in ALL.items() if k in ("NAM_SIDECHAIN", "NAM_KEY_FILTERS", "NAM_KEY_LISTEN", "NAM_KEY_LISTEN_OUT", "NAM_KEY_STEREO", "NAM_KEY_TITLE",
         "NAM_KEY_PAIRS", "NAM_KEY_CUT_OFF", "NAM_KEY_DELAY", "NAM_KEY_STUDIO", "NAM_TABLES_SDRAM")}


def run(*args, env=None):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("NAM_")}
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=FLOOR, env={**clean, "PYTHONUTF8": "1", **(env or {})})
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r.stdout


def test_every_name():
    """All 38 blocks: the same models and numbers, "SC" for "Key", nothing too long; without the flag the names of before."""
    ask = lambda flag: json.loads(run("-c", "import json, stage_sidechain as s, key_listen as k, clear_listen_arm as c, listen_warn_arm as w, key_listen_settings as o;"
        "print(json.dumps([[(m.name, m.pid, m.display, m.short, m.title, s.item_name(m), m.cuts) for m in s.MODELS],"
        "[k.DISPLAY, k.SHORT, k.NAME, c.MSG_TEXT.decode(), w.TEXT.decode(), '\\n'.join(o.SETTINGS[0].label)]]))", env={**ALL, "NAM_KEY_SC_NAMES": flag}).splitlines()[-1])
    (was, texts0), (now, texts1) = ask("0"), ask("1")
    assert len(was) == len(now) == 38
    assert texts0 == ["Key Listen", "Listen", "KeyListen", "Key Listen Off", "Key Listen On", "Key Listen\nOutput"]
    assert texts1 == ["SC Listen", "Listen", "KeyListen", "SC Listen Off", "SC Listen On", "SC Listen\nOutput"]
    for a, b in zip(was, now):
        assert a[:2] == b[:2] and a[5] == b[5]                                             # (the lists' names never had the word)
        assert b[2] == a[2].replace("Key", "SC") and b[4] == a[4].replace("Key", "SC")
        assert b[3].replace(" ", "") == a[3].replace(" ", "").replace("Key", "SC") and " SC" in b[3] and len(b[3]) <= 16, b[3]
        assert not re.search("Key", " ".join(b[2:5])) and len(b[2]) <= 25
    assert len({b[3] for b in now}) == 38
    assert [b[6] for b in now if b[6]] == [[["SC Low Cut", "SC LoCut"], ["SC High Cut", "SC HiCut"]]] * 2


@pytest.fixture(scope="module")
def pair(tmp_path_factory):
    import patch_amp as pa
    stock = os.environ.get("HX_FLOOR_HXF")
    if not stock:
        pytest.skip("HX_FLOOR_HXF is not set")
    if os.environ.get("HX_KEY_NAMES_PAIR"):
        paths = os.environ["HX_KEY_NAMES_PAIR"].split(":")
    else:
        d, paths = tmp_path_factory.mktemp("key_names"), []
        env = {"NAM_KERNEL": "nam_floor5", "NAM_MAX_BLOCKS": "16", "BROWSE": "1", **SMALL}      # (BROWSE: an Unbound page, as every mix has)
        run(ROOT / "tools" / "hxf.py", "unpack", stock, d / "s0.l6ia")
        run(FLOOR / "stage_slots2.py", d / "s0.l6ia", d / "s1.l6ia")
        run(FLOOR / "stage_model.py", d / "s1.l6ia", d / "s2.l6ia", env=env)
        for flag in "01":
            run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / f"c{flag}.l6ia", env={**env, "NAM_KEY_SC_NAMES": flag})
            run(FLOOR / "stage_main.py", d / f"c{flag}.l6ia", d / f"m{flag}.l6ia", env={**env, "NAM_KEY_SC_NAMES": flag})
            paths.append(str(d / f"m{flag}.l6ia"))
    return [pa.load_l6ia_from_any(p)[0] for p in paths]


@pytest.mark.firmware
def test_only_what_the_screen_shows(pair):
    """The DSP program, the graphs and the block data are the same; in the model database only shown names of our blocks differ."""
    import patch_amp as pa
    for k in range(16):
        try:
            a, b = (pa.get_entry_swapped(x, k) for x in pair)
        except Exception:                              # (entries that are no code or tables)
            continue
        assert a == b or k in (sm.E_MAIN, sc.E_DB), k
    a, b = (pa.parse_entry3_full(pa.get_entry_swapped(x, sc.E_DB)) for x in pair)
    assert len(a["models"]) == len(b["models"])
    n = 0
    for x, y in zip(a["models"], b["models"]):
        assert (x["name"], x["model_id"], x["blob_index"]) == (y["name"], y["model_id"], y["blob_index"])
        ours = "Key" in x["name"] and x["name"].startswith("HD2_")
        n += ours
        for p, q in zip(x["params"], y["params"], strict=True):
            strip = lambda r: repr({k: v for k, v in r.items() if k not in ("off", "meta", "displayName", "displayNameShort")})      # (name, range, default, slot)
            assert strip(p) == strip(q), (x["name"], p["name"])
            want = dict(p["meta"])
            if ours and p["name"] == "Key":
                assert "displayName" not in want
                want = {"displayName": "Sidechain", "displayNameShort": "SideChn", **want}
            elif ours:
                want = {k: v.replace("Key ", "SC ") if k.startswith("displayName") else v for k, v in want.items()}
            assert q["meta"] == want, (x["name"], p["name"])
    assert n >= 6


@pytest.mark.firmware
def test_no_key_left_on_the_screen(pair):
    """The main program: the texts we put in say SC; each model has the number and the DSP cost of before."""
    import patch_amp as pa
    a, b = (pa.get_entry_swapped(x, sm.E_MAIN) for x in pair)
    ours = re.compile(rb"(?:[ -~]{2,20}[a-zA-Z0-9] ?Key(?: St)?|Key Listen (?:On|Off)|Key Listen\nOutput)\0")
    was, left = {m.group()[:-1] for m in ours.finditer(a)}, {m.group()[:-1] for m in ours.finditer(b)}
    stock = {m.group()[:-1] for m in ours.finditer(pa.get_entry_swapped(pa.load_l6ia_from_any(os.environ["HX_FLOOR_HXF"])[0], sm.E_MAIN))}
    assert {b"Key Listen On", b"Key Listen Off"} <= was and len(was - stock) >= 8               # (Key Listen Output is an option of its own here)
    assert left <= stock, left - stock
    split = lambda t: re.sub(rb"(?<=[a-z])(?=[A-Z])", b" ", t)                             # ("NoiseGate Key St" is "Noise Gate SC St" now)
    lost = {t for t in was - stock if not any(x.replace(b"Key", b"SC") + b"\0" in b for x in (t, split(t)))}
    assert lost <= {b"Xotic SP Key"}, lost             # ("Xotic SP Comp SC" fits now)
    x, y = sm.Image(a), sm.Image(b)
    rows = []
    for im, whole in ((x, pair[0]), (y, pair[1])):
        name = {m["words"][2]: m["name"] for m in pa.parse_entry3_full(pa.get_entry_swapped(whole, sc.E_DB))["models"]}
        t, n = im.u32(sm.TAB1_BASE_PTRS[0]), pa._decode_thumb_movw(im.rd(sm.TAB1_CNT_INSN, 4))[1]
        rows.append([(name[ni], *rest) for ni, *rest in struct.iter_unpack("<IHHI", im.rd(t, 12 * n))])
    assert rows[0] == rows[1] and len(rows[0]) > 800
