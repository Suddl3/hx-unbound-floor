"""NAM_SIDECHAIN=1 (helix-floor/floor/stage_sidechain.py, input_tap.py; helix-floor/docs/SIDECHAIN.md): Dynamics ->
Sidechain/Key with Hard Gate Key, whose key comes from any input through InputTap.

The first tests need no firmware. The rest run the stages on the stock Floor 3.80.0 file (not in the repo: point
HX_FLOOR_HXF at Helix_Floor_v3.80.0_0x7d01f5efb.hxf): stage_slots2, stage_model, stage_sidechain, then stage_main with
the flag on, and the --check on the result; and the simulator must catch broken InputTap code. NAM_KEY_FILTERS=1
(step 2): the same with the key Low Cut / High Cut. NAM_KEY_LISTEN=1 (step 3, key_listen.py, key_listen_arm.py):
Key Listen, its system graphs (--graphs) and nam-lite GK30's ARM guards (their capstone tests). NAM_KEY_LISTEN_OUT=1
(step 4, key_listen_out.py, key_listen_settings.py, listen_store_arm.py): Key Listen Output, nam-lite GK33's routing.
"""
import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FLOOR = ROOT / "helix-floor" / "floor"
TOOLS = ROOT / "tools"
sys.path.insert(0, str(FLOOR))
import input_tap as it  # noqa: E402
import stage_sidechain as sc  # noqa: E402


def test_key_list_is_fixed():
    """Presets store the Key's index: the list only ever grows at its end (owner, 2026-12-14; Digital L / R, once 8 and
    9, taken out 2026-12-24 before the first release)."""
    assert it.KEYS[:18] == ["Self", "Guitar", "Aux", "Mic", "Return 1", "Return 2", "Return 3", "Return 4",
                            "USB 1", "USB 2", "USB 3", "USB 4", "USB 5", "USB 6", "USB 7",
                            "USB 8", "Variax", "Variax Mags"]
    assert it.MAP[1] == (29, it.GTR, 2) and it.MAP[3] == (28, it.MIC, 0) and it.MAP[17] == (31, it.VDI, 1)


def test_input_tap_fits_its_regions():
    secs, syms, code, (na, nb) = it.assemble()
    assert na <= it.A_HI - it.A_LO and nb <= it.B_HI - it.B_LO and na + nb == len(code)
    assert all(it.A_LO <= a < it.A_HI or it.B_LO <= a < it.B_HI for a in code)


def test_ids_and_names():
    assert sc.MODEL_PID == 382 and sc.MODEL_PID <= 832          # fixed: saved presets name it
    assert sc.MODEL_PID not in (380, 383, 516, 517, 572, 768)  # NAM A2 Lite, Full, Lite 16, Full's engine, Lite 14, Pedal
    assert len(sc.SHORT) <= 16 and len(sc.DISPLAY) <= 25 and len(sc.FOLDER[1]) <= 25
    assert sc.FOLDER == (3, "Sidechain" if sc.KEY_TITLE else "Sidechain/Key") and sc.COST > sc.SRC_COST


def test_key_filter_layout():
    """GK11's member order (passed on the unit): InputTap, high-pass, low-pass, core, Level, output."""
    a, b = sc.Layout(False), sc.Layout(True)
    assert a.types == [0, 0, it.TAP_ID, sc.CORE, sc.LEVEL, 0] and a.n_par == 6 and a.cost == 140
    assert b.types == [0, 0, it.TAP_ID, sc.BIQUAD, sc.BIQUAD, sc.CORE, sc.LEVEL, 0] and b.n_par == 8 and b.cost == 195
    assert b.slot_move == {3: 6, 4: 7, 5: 8} and (b.core_path, b.level_path) == (6, 7)
    assert [(f[0], f[1], f[3]) for f in sc.FILTERS] == [(4, 4, 7), (5, 3, 8)]     # high-pass type 4, low-pass 3
    assert [f[5] for f in sc.FILTERS] == ["LowCut", "HighCut"]                    # the EQ donor's parameters and labels


def test_key_listen_layout():
    """ListenWrite between Level and the output (GK30's order); Key Listen on slot 9, root port 0."""
    import key_listen as kl
    c = sc.Layout(True, True)
    assert c.types == [0, 0, it.TAP_ID, sc.BIQUAD, sc.BIQUAD, sc.CORE, sc.LEVEL, kl.LW_ID, 0]
    assert c.n_par == 9 and c.cost == 205 and c.lw_member == 7 and c.slot_move == {3: 6, 4: 7, 5: 9}
    assert (kl.SLOT, kl.PORT, kl.LBUS, kl.HBUS) == (9, 0, 11, 10) and kl.LABELS == ("Off", "On")
    assert (kl.LW_ID, kl.LR_ID) == (0x838, 0x105)
    code, syms = kl.assemble()                             # in two dead areas, clear of the stock code kept beside them
    assert all(any(lo <= a < hi for lo, hi in kl.AREA_CRC) and not any(lo <= a < hi for lo, hi in kl.KEEP) for a in code)
    assert syms["LW"] == kl.AREA_W[0] and syms["LR"] == kl.AREA_R[0] and kl.WAH_REC not in kl.rows(syms)


def test_key_listen_model_table():
    import key_listen as kl
    import listen_table_arm as lt
    assert lt.MODELS == [(sc.NAME, sc.MODEL_PID, kl.SLOT - 1)] == [(sc.MONO.name, 382, 8)]   # (no NAM_KEY_STEREO here)


# ---- with the stock Floor file ----

def run(*args, env=None):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("NAM_")}
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, cwd=ROOT,
                       env={**clean, "PYTHONUTF8": "1", **(env or {})})
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    return r.stdout


@pytest.fixture(scope="module")
def stock():
    p = os.environ.get("HX_FLOOR_HXF")
    if not p:
        pytest.skip("HX_FLOOR_HXF is not set")
    return p


@pytest.fixture(scope="module")
def built(stock, tmp_path_factory):
    d = tmp_path_factory.mktemp("sidechain")
    env = {"NAM_KERNEL": "nam_floor5", "NAM_MAX_BLOCKS": "16"}
    run(TOOLS / "hxf.py", "unpack", stock, d / "s0.l6ia")
    run(FLOOR / "stage_slots2.py", d / "s0.l6ia", d / "s1.l6ia")
    run(FLOOR / "stage_model.py", d / "s1.l6ia", d / "s2.l6ia", env=env)
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "s3.l6ia", env={**env, "NAM_SIDECHAIN": "1"})
    log_main = run(FLOOR / "stage_main.py", d / "s3.l6ia", d / "s4.l6ia", env={**env, "NAM_SIDECHAIN": "1"})
    return d, log_sc, log_main


def test_stage_and_check(built):
    d, log_sc, log_main = built
    assert "sidechain: simulator PASS" in log_sc and "Hard Gate Key" in log_sc
    assert "new folder 'Sidechain/Key' = subcategory 3 of category 3" in log_main
    assert "Sidechain/Key rows and folder" in log_main
    out = run(FLOOR / "stage_sidechain.py", "--check", d / "s4.l6ia", env={"NAM_SIDECHAIN": "1"})
    assert "InputTap code, row and simulator PASS" in out


def test_only_its_entries_change(built):
    import patch_amp as pa
    d, _, _ = built
    a, _ = pa.load_l6ia_from_any(str(d / "s2.l6ia"))
    b, _ = pa.load_l6ia_from_any(str(d / "s3.l6ia"))
    for k in range(16):
        try:
            same = pa.get_entry_swapped(a, k) == pa.get_entry_swapped(b, k)
        except IndexError:
            break
        assert same == (k not in (2, 4, 5)), f"Entry {k}"


@pytest.mark.parametrize("old,new", [
    ("        R3 = 36;\n", "        R3 = 37;\n"),           # USB on the wrong link channel
    ("gtr:    R2 = 2;", "gtr:    R2 = 1;"),               # Guitar: one ADC half only
    ("        IF LE RTS (LR);", "        IF LT RTS (LR);"),  # Self no longer returns at once
    ("        R1 = 18;\n        COMP", "        R1 = 19;\n        COMP"),   # index 18 not silent
])
def test_simulator_catches(stock, monkeypatch, old, new):
    import l6ia
    import patch_amp as pa
    import graph_lib as gl
    data, _ = pa.load_l6ia_from_any(stock)
    e = l6ia.parse(data)[2]
    pm, dm = gl.ldr_view(gl.e2_words(data[e['payload_off']: e['payload_off'] + e['payload_len']]))
    assert it.SRC.count(old) == 1
    monkeypatch.setattr(it, "SRC", it.SRC.replace(old, new))
    _, _, code, _ = it.assemble()
    fails, _, _ = it.simulate({**pm, **code}, dm)
    assert fails


def test_e0_rows_refuse_a_taken_id(built):
    import patch_amp as pa
    import stage_main as sm
    d, _, _ = built
    data, _ = pa.load_l6ia_from_any(str(d / "s3.l6ia"))
    im = sm.Image(pa.get_entry_swapped(data, 0))
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, 4))
    free = [380, 381, 382, 518]
    assert sc.e0_rows(im, sm, db, free, [380])[0] == struct.pack('<IHHI', pa.find_model(db, sc.NAME)['words'][2],
                                                                  382, 0, sc.COST)
    for f, taken in (([380, 381, 518], [380]), (free, [380, 382])):
        with pytest.raises(AssertionError, match="preset id 382"):
            sc.e0_rows(im, sm, db, f, taken)


# ---- NAM_KEY_FILTERS=1 (step 2) ----

@pytest.fixture(scope="module")
def built_kf(built):
    d = built[0]
    env = {"NAM_KERNEL": "nam_floor5", "NAM_MAX_BLOCKS": "16", "NAM_SIDECHAIN": "1", "NAM_KEY_FILTERS": "1"}
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "kf3.l6ia", env=env)
    log_main = run(FLOOR / "stage_main.py", d / "kf3.l6ia", d / "kf4.l6ia", env=env)
    return d, log_sc, log_main


def test_key_filters_stage_and_check(built_kf):
    d, log_sc, log_main = built_kf
    assert "key filters (NAM_KEY_FILTERS)" in log_sc and "DSP cost 195" in log_sc
    assert "DSP cost 195" in log_main and "Table 2 row (8 parameters)" in log_main
    env = {"NAM_SIDECHAIN": "1", "NAM_KEY_FILTERS": "1"}
    out = run(FLOOR / "stage_sidechain.py", "--check", d / "kf4.l6ia", env=env)
    assert "simulator PASS" in out and "key filters" in out
    # a KF image is not an SC image, and the other way round
    for path, flags in ((d / "kf4.l6ia", {"NAM_SIDECHAIN": "1"}), (d / "s4.l6ia", env)):
        r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), "--check", str(path)], cwd=ROOT,
                           capture_output=True, text=True,
                           env={**{k: v for k, v in os.environ.items() if not k.startswith("NAM_")}, **flags})
        assert r.returncode != 0


def test_key_filters_only_its_entries_change(built_kf):
    import patch_amp as pa
    d, _, _ = built_kf
    a, _ = pa.load_l6ia_from_any(str(d / "s3.l6ia"))
    b, _ = pa.load_l6ia_from_any(str(d / "kf3.l6ia"))
    assert pa.get_entry_swapped(a, 2) == pa.get_entry_swapped(b, 2), "the key filters change no DSP code"
    db = pa.parse_entry3_full(pa.get_entry_swapped(b, 4))
    k = pa.find_model(db, sc.NAME)
    assert [p['name'] for p in k['params']][5:] == ["Key", "KeyLowCut", "KeyHighCut"]
    assert [p['displayName'] for p in k['params']][6:] == ["Low Cut", "High Cut"]      # the EQ's labels (SCL1)
    assert [p['displayNameShort'] for p in k['params']][6:] == ["", "Hi Cut"]


def test_key_filters_need_sidechain(built):
    d = built[0]
    r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), str(d / "s2.l6ia"), str(d / "x.l6ia")],
                       cwd=ROOT, capture_output=True, text=True,
                       env={**{k: v for k, v in os.environ.items() if not k.startswith("NAM_")}, "NAM_KEY_FILTERS": "1"})
    assert r.returncode != 0 and "needs NAM_SIDECHAIN=1" in r.stderr


# ---- NAM_KEY_LISTEN=1 (step 3) ----

KL_ENV = {"NAM_KERNEL": "nam_floor5", "NAM_MAX_BLOCKS": "16", "NAM_SIDECHAIN": "1", "NAM_KEY_FILTERS": "1",
          "NAM_KEY_LISTEN": "1"}


@pytest.fixture(scope="module")
def built_kl(built):
    pytest.importorskip("capstone")
    d = built[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "kl3.l6ia", env=KL_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "kl3.l6ia", d / "kl4.l6ia", env=KL_ENV)
    log_g = run(FLOOR / "stage_sidechain.py", "--graphs", d / "kl4.l6ia", d / "kl5.l6ia", env=KL_ENV)
    return d, log_sc, log_main, log_g


def test_key_listen_stage_and_check(built_kl):
    d, log_sc, log_main, log_g = built_kl
    assert "key listen (NAM_KEY_LISTEN)" in log_sc and "DSP cost 205" in log_sc and "simulator PASS" in log_sc
    assert "Key Listen guards at 0x2807" in log_main
    assert "DSP0 member 85 reads bus 11" in log_g and "ListenRead 0x105" in log_g
    out = run(FLOOR / "stage_sidechain.py", "--check", d / "kl5.l6ia", env=KL_ENV)
    assert "key listen (ListenRead DSP1 member 197, simulator PASS" in out


def test_key_listen_refuses(built_kl):
    """--check needs the system graphs; --graphs runs once; a KL image is not a KF image."""
    d = built_kl[0]
    kf = {k: v for k, v in KL_ENV.items() if k != "NAM_KEY_LISTEN"}
    for args, flags in ((("--check", d / "kl4.l6ia"), KL_ENV), (("--graphs", d / "kl5.l6ia", d / "x.l6ia"), KL_ENV),
                        (("--check", d / "kl5.l6ia"), kf)):
        r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), *map(str, args)], cwd=ROOT,
                           capture_output=True, text=True,
                           env={**{k: v for k, v in os.environ.items() if not k.startswith("NAM_")}, **flags})
        assert r.returncode != 0, args


def test_key_listen_only_its_entries_change(built_kl):
    import patch_amp as pa
    d = built_kl[0]
    a, _ = pa.load_l6ia_from_any(str(d / "kf3.l6ia"))
    b, _ = pa.load_l6ia_from_any(str(d / "kl3.l6ia"))
    for k in range(16):
        try:
            same = pa.get_entry_swapped(a, k) == pa.get_entry_swapped(b, k)
        except IndexError:
            break
        assert same == (k not in (2, 4, 5)), f"Entry {k}"
    a, _ = pa.load_l6ia_from_any(str(d / "kl4.l6ia"))
    b, _ = pa.load_l6ia_from_any(str(d / "kl5.l6ia"))
    for k in range(16):
        try:
            same = pa.get_entry_swapped(a, k) == pa.get_entry_swapped(b, k)
        except IndexError:
            break
        assert same == (k != 5), f"--graphs: Entry {k}"
    db = pa.parse_entry3_full(pa.get_entry_swapped(b, 4))
    k = pa.find_model(db, sc.NAME)
    assert [p['name'] for p in k['params']][5:] == ["Key", "KeyLowCut", "KeyHighCut", "KeyListen"]


@pytest.mark.parametrize("old,new", [
    ("        R15 = 0.5;\n", "        R15 = 0.25;\n"),             # the flag threshold
    ("        IF GE R3 = PASS R0;", "        IF GT R3 = PASS R0;"),  # left: the 0.5 edge
    ("        R3 = 32;\n", "        R3 = 16;\n"),                 # DSP0's feed: link channel 1, not 2
    ("        PM(16, I12) = R2;", "        NOP;"),                  # the flag half of bus 11 not zeroed
    ("        M2 = 1;\n", ""),                                    # M2 left as the executor set it
])
def test_key_listen_simulator_catches(stock, monkeypatch, old, new):
    import key_listen as kl
    import l6ia
    import patch_amp as pa
    import graph_lib as gl
    data, _ = pa.load_l6ia_from_any(stock)
    e = l6ia.parse(data)[2]
    pm, dm = gl.ldr_view(gl.e2_words(data[e['payload_off']: e['payload_off'] + e['payload_len']]))
    assert kl.SRC.count(old) == 1
    monkeypatch.setattr(kl, "SRC", kl.SRC.replace(old, new))
    code, syms = kl.assemble()
    with pytest.raises(AssertionError):
        kl.simulate({**pm, **code}, dm, syms)


@pytest.mark.parametrize("script", __import__("key_listen_arm").TESTS)
def test_key_listen_guards(stock, script):
    """nam-lite GK30's guard tests (capstone's Thumb interpreter on the stock ARM code)."""
    pytest.importorskip("capstone")
    run(FLOOR / script)


# ---- NAM_KEY_LISTEN_OUT=1 (step 4) ----

KLO_ENV = {**KL_ENV, "NAM_KEY_LISTEN_OUT": "1", "BROWSE": "1"}      # (BROWSE: an Unbound page, as every mix has)


def test_key_listen_out_layout():
    """Listen Output adds no member: the same composite as Key Listen. The setting is a field of a settings pack word
    (key_listen_settings.py); the reads of buses 2..5 (1/4", XLR, Digital L / R); slot 55 of HD2_AppDSP1."""
    import key_listen as kl
    import key_listen_out as klo
    import key_listen_settings as kls
    import settings
    import listen_store_arm as ls
    c, o = sc.Layout(True, True), sc.Layout(True, True, True)
    assert o.types == c.types and o.n_par == c.n_par and o.cost == c.cost and o.lx is klo and c.lx is kl
    assert (ls.VID, ls.WORD) == (kls.VID, kls.WORD) == (0xBD, 132) and (ls.MIN, ls.MAX) == (klo.MIN, klo.MAX)
    assert kls.SETTINGS[0].choices == ("Phones", 'Phones+1/4"', "Phones+XLR", "Phones+Digital")
    assert len(kls.SETTINGS[0].choices) == klo.MAX and kls.SETTINGS[0].default == 0
    settings.check(kls.SETTINGS[0])
    assert klo.OUT_BUSES == (2, 3, 4, 5) and klo.BUS_OUT == {2: 2, 3: 3, 4: 4, 5: 4} and klo.SLOT == 55
    assert (klo.MIN, klo.MAX, klo.DEFAULT, klo.LO_ID) == (1, 4, 1, kl.LR_ID)
    code, syms = klo.assemble()                            # ListenWrite as Key Listen's; in the same two areas
    assert all(any(lo <= a < hi for lo, hi in kl.AREA_CRC) for a in code) and syms["LW"] == kl.assemble()[1]["LW"]
    assert set(klo.rows(syms)) == set(kl.rows(kl.assemble()[1])) == {kl.LW_REC, kl.LR_REC}


@pytest.fixture(scope="module")
def built_klo(built_kl):
    d = built_kl[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "klo3.l6ia", env=KLO_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "klo3.l6ia", d / "klo4.l6ia", env=KLO_ENV)
    log_g = run(FLOOR / "stage_sidechain.py", "--graphs", d / "klo4.l6ia", d / "klo5.l6ia", env=KLO_ENV)
    return d, log_sc, log_main, log_g


def test_key_listen_out_stage_and_check(built_klo):
    d, log_sc, log_main, log_g = built_klo
    assert "key listen output (NAM_KEY_LISTEN_OUT)" in log_sc and "DSP cost 205" in log_sc
    assert "0xbd key_listen.output at 0x280c3e4c" in log_main and "Key Listen Output routing (hook W + B)" in log_main
    assert "-> ListenOut 0x105" in log_g and "123 (bus 2), 145 (bus 3), 167 (bus 4), 182 (bus 5)" in log_g
    assert "Entry 4 keyListenOutput" in log_g
    out = run(FLOOR / "stage_sidechain.py", "--check", d / "klo5.l6ia", env=KLO_ENV)
    assert "key listen output (ListenOut DSP1 members 197 and 123, 145, 167, 182; HD2_AppDSP1 slot 55" in out


def test_key_listen_out_refuses(built_klo):
    """--check needs --graphs; --graphs runs once; a KLO image is not a KL image, nor the other way round; the flag
    needs NAM_KEY_LISTEN."""
    d = built_klo[0]
    for args, flags in ((("--check", d / "klo4.l6ia"), KLO_ENV), (("--graphs", d / "klo5.l6ia", d / "x.l6ia"), KLO_ENV),
                        (("--check", d / "klo5.l6ia"), KL_ENV), (("--check", d / "kl5.l6ia"), KLO_ENV)):
        r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), *map(str, args)], cwd=ROOT,
                           capture_output=True, text=True,
                           env={**{k: v for k, v in os.environ.items() if not k.startswith("NAM_")}, **flags})
        assert r.returncode != 0, args
    flags = {k: v for k, v in KLO_ENV.items() if k != "NAM_KEY_LISTEN"}
    r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), str(d / "s2.l6ia"), str(d / "x.l6ia")],
                       cwd=ROOT, capture_output=True, text=True,
                       env={**{k: v for k, v in os.environ.items() if not k.startswith("NAM_")}, **flags})
    assert r.returncode != 0 and "needs NAM_KEY_LISTEN=1" in r.stderr


def test_key_listen_out_only_its_entries_change(built_klo):
    """Against Key Listen: the DSP code (Entry 2); stage_main adds the hooks (Entry 0); --graphs also writes HD2_AppDSP1's
    parameter (Entry 4), its blob and the output reads (Entry 5), and hook W's string index (Entry 0)."""
    import patch_amp as pa
    d = built_klo[0]

    def changed(x, y):
        a, _ = pa.load_l6ia_from_any(str(d / x))
        b, _ = pa.load_l6ia_from_any(str(d / y))
        out = []
        for k in range(16):
            try:
                if pa.get_entry_swapped(a, k) != pa.get_entry_swapped(b, k):
                    out.append(k)
            except IndexError:
                break
        return out
    assert changed("kl3.l6ia", "klo3.l6ia") == [2]
    assert changed("kl4.l6ia", "klo4.l6ia") == [0, 2, 9]     # (9: the Unbound icon, in every build with settings)
    assert changed("klo4.l6ia", "klo5.l6ia") == [0, 4, 5]
    b, _ = pa.load_l6ia_from_any(str(d / "klo5.l6ia"))
    db = pa.parse_entry3_full(pa.get_entry_swapped(b, 4))
    app = pa.find_model(db, "HD2_AppDSP1")
    assert len(app['params']) == 58
    p = app['params'][-1]
    assert (p['name'], p['type'], p['slot']) == ("keyListenOutput", 2, 55)
    assert struct.unpack('<3i', struct.pack('<3f', p['min'], p['max'], p['default'])) == (1, 4, 1)


@pytest.mark.parametrize("old,new", [
    ("        IF GE R7 = PASS R0;", "        IF GT R7 = PASS R0;"),   # left: the 0.5 edge
    ("        R3 = 32;\n", "        R3 = 16;\n"),                  # DSP0's feed: link channel 1, not 2 (phones hand-over)
    ("        M2 = 1;                 // every", "        //"),       # M2 left as the executor set it
    ("        IF EQ R4 = PASS R3;", "        NOP;"),                  # Digital R (bus 5) not counted as Digital
    ("        COMP(R5, R4);", "        COMP(R5, R3);"),                # the output's own value not compared
    ("lc1:    DM(0xe70c2) = R2;", "lc1:    DM(0xe70c3) = R2;"),       # the control writes the wrong word
    ("        R2 = FIX F2;", "        NOP;"),                         # a float value not made int
])
def test_key_listen_out_simulator_catches(stock, monkeypatch, old, new):
    import key_listen_out as klo
    import l6ia
    import patch_amp as pa
    import graph_lib as gl
    data, _ = pa.load_l6ia_from_any(stock)
    e = l6ia.parse(data)[2]
    pm, dm = gl.ldr_view(gl.e2_words(data[e['payload_off']: e['payload_off'] + e['payload_len']]))
    assert klo.SRC.count(old) == 1
    monkeypatch.setattr(klo, "SRC", klo.SRC.replace(old, new))
    code, syms = klo.assemble()
    with pytest.raises(AssertionError):
        klo.simulate({**pm, **code}, dm, syms)


@pytest.mark.parametrize("script", __import__("key_listen_arm").TESTS_OUT)
def test_key_listen_out_arm(stock, script):
    """nam-lite GK33's hooks W / B (store write, boot), on the stock ARM code."""
    pytest.importorskip("capstone")
    run(FLOOR / script)


# ---- NAM_KEY_STEREO=1: Hard Gate Key Stereo (docs/HGK_STEREO_PLAN.md, HGS1) ----

def test_stereo_layout():
    """Hard Gate Stereo's 10 members with InputTap after the L + R sum (member 1 -> buffer 2), the two filters, and
    ListenWrite before the output; the mono layout as before the per-model refactor."""
    import key_listen as kl
    m = sc.STEREO
    a = sc.Layout(True, True, model=m)
    assert a.types == [0, sc.SUM, it.TAP_ID, sc.BIQUAD, sc.BIQUAD, sc.CORE, sc.LEVEL, 0, 0, sc.CORE, sc.LEVEL, 0,
                       kl.LW_ID, 0]
    assert a.slot_move == {3: 6, 4: 7, 5: 8, 6: 9, 7: 10, 8: 11, 9: 12, 10: 14}
    assert a.member_move == [0, 1, 5, 6, 7, 8, 9, 10, 11, 13] and a.lw_member == 12
    assert (a.core_paths, a.level_paths) == ([6, 10], [7, 11]) and a.cost == 308 and a.n_par == 9
    assert m.key == [2] and m.pid == 518 and m.folder == 1 and m.tree == [2, 3, 4, 7, 8] and m.meter == 7
    assert (m.display, m.short) == ("Hard Gate Key Stereo", "Hard Gate Key St") and len(m.short) == 16
    b = sc.Layout(True, True)
    assert b.model is sc.MONO and b.member_move == [0, 1, 5, 6, 8] and b.lw_member == 7 and b.cost == 205
    assert sc.MONO.key == [1] and sc.MONO.pid == 382 and sc.LAYS == [sc.LAY]          # (no NAM_KEY_STEREO here)


def test_noise_gate_layouts():
    """NAM_KEY_NOISE: Hard Gate Key's member order with Noise Gate's core; 3 stock knobs, so Key 4 .. Listen 7."""
    import key_listen as kl
    a, b = sc.Layout(True, True, model=sc.NOISE), sc.Layout(True, True, model=sc.NOISE_ST)
    h, g = sc.Layout(True, True), sc.Layout(True, True, model=sc.STEREO)
    core = lambda ts: [sc.CORE if t == sc.NOISE_CORE else t for t in ts]
    assert (core(a.types), core(b.types)) == (h.types, g.types) and sc.CORE not in a.types + b.types
    assert (a.member_move, b.member_move) == (h.member_move, g.member_move)
    assert (a.cost, b.cost) == (240, 280) and a.n_par == b.n_par == a.listen_slot == b.listen_slot == 7
    assert [m.pid for m in (sc.MONO, sc.STEREO, sc.NOISE, sc.NOISE_ST)] == [382, 518, 381, 605]    # fixed: presets name them
    assert all(len(m.short) <= 16 for m in (sc.NOISE, sc.NOISE_ST))


def test_added_knobs_follow_the_stock_ones():
    """Key, Low Cut, High Cut and Key Listen come right after the stock model's own knobs, whatever their number."""
    import copy
    import key_listen as kl
    for n_src in (3, 5):
        m = copy.copy(sc.MONO)
        m.n_src = n_src
        a = sc.Layout(True, True, model=m)
        assert (a.key_slot, [fl[3] for fl in a.filters], a.listen_slot) == (n_src + 1, [n_src + 2, n_src + 3], n_src + 4)
        assert a.n_par == a.listen_slot and kl.param(a.listen_slot)['raw'][4] == a.listen_slot
        assert [fl[:3] + fl[4:] for fl in a.filters] == [fl[:3] + fl[4:] for fl in sc.FILTERS]
    assert a.filters == sc.FILTERS and a.listen_slot == kl.SLOT           # Hard Gate's, as before


def test_stereo_stock_model(stock):
    import patch_amp as pa
    import graph_lib as gl
    data, _ = pa.load_l6ia_from_any(stock)
    b0 = gl.blob(gl.e2_words(pa.get_entry_swapped(data, 5)), 0)
    for m in (sc.MONO, sc.STEREO, sc.NOISE, sc.NOISE_ST, sc.COMP, sc.COMP_ST):
        sc.check_stock_gate(b0, m)                     # header, types, kinds, every member's buffers


ST_ENV = {**KLO_ENV, "NAM_KEY_STEREO": "1"}


@pytest.fixture(scope="module")
def built_st(built_klo):
    d = built_klo[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "st3.l6ia", env=ST_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "st3.l6ia", d / "st4.l6ia", env=ST_ENV)
    log_g = run(FLOOR / "stage_sidechain.py", "--graphs", d / "st4.l6ia", d / "st5.l6ia", env=ST_ENV)
    return d, log_sc, log_main, log_g


def test_stereo_stage_and_check(built_st):
    d, log_sc, log_main, log_g = built_st
    assert "'Hard Gate Key Stereo' (HD2_GateHardGateKeyStereo)" in log_sc and "DSP cost 308" in log_sc
    assert "HD2_GateHardGateStereo (0x600035) with InputTap as member 2 (key buffer 2; 14 members" in log_sc
    assert "preset id 518, DSP cost 308" in log_main and \
        "Table 2 row (9 parameters) 'Hard Gate Key St', word 20 0x10500" in log_main
    assert "Table 2 row (9 parameters) 'Hard Gate Key', word 20 0x500" in log_main and "2 items" in log_main
    import patch_amp as pa
    import listen_table_arm as lt
    two = lt.build([(sc.MONO.name, 382, 8), (sc.STEREO.name, 518, 8)])[0]
    one = lt.build([(sc.MONO.name, 382, 8)])[0]
    e0 = {f: pa.get_entry_swapped(pa.load_l6ia_from_any(str(d / f))[0], 0) for f in ("st5.l6ia", "klo5.l6ia")}
    assert e0["st5.l6ia"].count(two) == 1 and two[-8:] == bytes.fromhex("7e01083606020836")   # the guards' table
    assert e0["klo5.l6ia"].count(one) == 1 and two not in e0["klo5.l6ia"]
    out = run(FLOOR / "stage_sidechain.py", "--check", d / "st5.l6ia", env=ST_ENV)
    import re
    c = [int(x, 16) for x in re.findall(r"'Hard Gate Key(?: Stereo)?' on composite (0x[0-9a-f]+)", out)]
    assert len(c) == 2 and c[1] == c[0] + 1 and "preset id 382; 'Hard Gate Key Stereo'" in out and "preset id 518" in out


def test_stereo_refuses(built_st):
    """--check knows which models to expect; the flag needs NAM_SIDECHAIN."""
    d = built_st[0]
    clean = {k: v for k, v in os.environ.items() if not k.startswith("NAM_")}
    for args, flags in ((("--check", d / "st5.l6ia"), KLO_ENV), (("--check", d / "klo5.l6ia"), ST_ENV),
                        ((d / "s2.l6ia", d / "x.l6ia"), {"NAM_KEY_STEREO": "1"})):
        r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), *map(str, args)], cwd=ROOT,
                           capture_output=True, text=True, env={**clean, **flags})
        assert r.returncode != 0, args


def test_stereo_only_adds(built_st):
    """Against the mono-only build: no DSP code (Entry 2 the same); the mono model, its composite and blob as they
    were; the stereo model after it."""
    import patch_amp as pa
    import graph_lib as gl
    d = built_st[0]
    a, _ = pa.load_l6ia_from_any(str(d / "klo5.l6ia"))
    b, _ = pa.load_l6ia_from_any(str(d / "st5.l6ia"))
    diff = [k for k in range(16) if pa.get_entry_swapped(a, k) != pa.get_entry_swapped(b, k)]
    assert diff == [0, 4, 5]
    wa, wb = gl.e2_words(pa.get_entry_swapped(a, 5)), gl.e2_words(pa.get_entry_swapped(b, 5))
    da, db_ = pa.parse_entry3_full(pa.get_entry_swapped(a, 4)), pa.parse_entry3_full(pa.get_entry_swapped(b, 4))
    ka, kb = pa.find_model(da, sc.NAME), pa.find_model(db_, sc.NAME)
    assert ka['blob_index'] == kb['blob_index'] and gl.blob(wa, ka['blob_index']) == gl.blob(wb, kb['blob_index'])
    blob = gl.blob(wa, ka['blob_index'])
    comp = blob[blob[2] + 1]
    ba, bb = gl.blob(wa, 0), gl.blob(wb, 0)                # (the mono block sits 7 words later: one more header
    same = lambda b, r: ([r[c] for c in range(20) if c not in (2, 8, 10, 12)],   # slot before it; lists the same)
                         gl.io(b, r, 7), gl.io(b, r, 9), gl.init_list(b, r))
    assert [same(ba, r) for r in gl.table(ba, comp)] == [same(bb, r) for r in gl.table(bb, comp)]
    assert gl.header(ba, comp)[1][:3] == gl.header(bb, comp)[1][:3]
    noff = lambda ps: [{x: q[x] for x in q if x != 'off'} for q in ps]
    assert repr(noff(ka['params'])) == repr(noff(kb['params']))
    ks = pa.find_model(db_, sc.STEREO.name)
    assert ks['blob_index'] == kb['blob_index'] + 1
    assert [p['name'] for p in ks['params']] == [p['name'] for p in kb['params']]   # presets: the same names


def test_stereo_composite_and_blob(built_st):
    """The key reaches both cores: InputTap writes buffer 2 (after the sum), the filters run on it, member 8 copies
    it to buffer 4 for the left core, ListenWrite reads it. Every knob still writes both cores, Level both Levels;
    Key, the cuts and Listen as on mono; the meter reads the left core."""
    import patch_amp as pa
    import graph_lib as gl
    import model_blob as mb
    import key_listen as kl
    d = built_st[0]
    data, _ = pa.load_l6ia_from_any(str(d / "st5.l6ia"))
    w = gl.e2_words(pa.get_entry_swapped(data, 5))
    b0 = gl.blob(w, 0)
    k = pa.find_model(pa.parse_entry3_full(pa.get_entry_swapped(data, 4)), sc.STEREO.name)
    blob = gl.blob(w, k['blob_index'])
    comp = blob[blob[2] + 1]
    t = gl.table(b0, comp)
    io = [(r[6], gl.io(b0, r, 7), gl.io(b0, r, 9)) for r in t]
    assert io == [(0, [], [0, 1]), (sc.SUM, [0, 1], [2]), (it.TAP_ID, [], [2]), (sc.BIQUAD, [2], [2]),
                  (sc.BIQUAD, [2], [2]), (sc.CORE, [1, 2], [1]), (sc.LEVEL, [1], [1]), (0, [0], [3]), (0, [2], [4]),
                  (sc.CORE, [3, 4], [3]), (sc.LEVEL, [3], [3]), (0, [3], [0]), (kl.LW_ID, [2], []), (0, [0, 1], [])]
    assert gl.header(b0, comp)[1][:3] == [1, 5, 14]                 # (word 0: + ListenWrite's enable)
    assert gl.init_list(b0, t[1]) == gl.init_list(b0, gl.table(b0, sc.STEREO.comp)[1])   # the sum's -6 dB gains
    assert gl.init_list(b0, t[3]) == gl.init_list(b0, t[4]) == []
    x = mb.Blob.load(blob)
    assert not mb.stock_rules(x)
    wr = sc.writers_of(x)
    by_slot = {}
    for path, pid, kind, ops, slots in wr:
        for s in slots:
            by_slot.setdefault(s, []).append((path[0], pid))
    assert by_slot == {1: [(6, 1), (10, 1)], 2: [(6, 2), (10, 2)], 3: [(6, 3), (10, 3)], 4: [(6, 4), (10, 4)],
                       5: [(11, 1), (7, 1)], 6: [(3, 1)], 7: [(4, 2)], 8: [(5, 2)], 9: [(0, kl.PORT)]}, by_slot
    rd = [x.value(x.pm[nd[0] + 1]) for nd in gl.map_tables(x.pm)[0] if nd[3] == sc.READ_OP]
    assert rd == [[10]]
    assert x.pm[23] == len(x.sub) == 8


@pytest.mark.parametrize("script", __import__("key_listen_arm").TESTS + __import__("key_listen_arm").TESTS_OUT)
def test_guards_with_stereo(stock, script):
    """Every Key Listen guard test as a NAM_KEY_STEREO build runs them (the table holds 382 and 518)."""
    pytest.importorskip("capstone")
    run(FLOOR / script, env=ST_ENV)


# ---------------------------------------------------------------- NAM_KEY_NOISE: Noise Gate Key, mono and stereo
NK_ENV = {**ST_ENV, "NAM_KEY_NOISE": "1"}


@pytest.fixture(scope="module")
def built_nk(built_st):
    d = built_st[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "nk3.l6ia", env=NK_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "nk3.l6ia", d / "nk4.l6ia", env=NK_ENV)
    log_g = run(FLOOR / "stage_sidechain.py", "--graphs", d / "nk4.l6ia", d / "nk5.l6ia", env=NK_ENV)
    return d, log_sc, log_main, log_g


def test_noise_stage_and_check(built_nk):
    d, log_sc, log_main, log_g = built_nk
    assert "'Noise Gate Key' (HD2_GateNoiseGateKeyMono)" in log_sc and "'Noise Gate Key Stereo'" in log_sc
    assert "preset id 381, DSP cost 240" in log_main and "preset id 605, DSP cost 280" in log_main and "4 items" in log_main
    assert "Table 2 row (7 parameters) 'Noise Gate Key', word 20 0x500" in log_main
    assert "Table 2 row (7 parameters) 'NoiseGate Key St', word 20 0x10500" in log_main
    import patch_amp as pa
    import listen_table_arm as lt
    rows = lt.build([("", 382, 8), ("", 518, 8), ("", 381, 6), ("", 605, 6)])[0]
    e0 = pa.get_entry_swapped(pa.load_l6ia_from_any(str(d / "nk5.l6ia"))[0], 0)
    assert e0.count(rows) == 1                                                                 # the guards' table
    out = run(FLOOR / "stage_sidechain.py", "--check", d / "nk5.l6ia", env=NK_ENV)
    assert "'Noise Gate Key' on composite" in out and "preset id 381" in out and "preset id 605" in out


def test_noise_only_adds(built_nk):
    """Against the Hard Gate Key build: no DSP code (Entry 2 the same); both Hard Gate models as they were."""
    import patch_amp as pa
    import graph_lib as gl
    d = built_nk[0]
    a, _ = pa.load_l6ia_from_any(str(d / "st5.l6ia"))
    b, _ = pa.load_l6ia_from_any(str(d / "nk5.l6ia"))
    assert [k for k in range(16) if pa.get_entry_swapped(a, k) != pa.get_entry_swapped(b, k)] == [0, 4, 5]
    wa, wb = gl.e2_words(pa.get_entry_swapped(a, 5)), gl.e2_words(pa.get_entry_swapped(b, 5))
    da, db_ = pa.parse_entry3_full(pa.get_entry_swapped(a, 4)), pa.parse_entry3_full(pa.get_entry_swapped(b, 4))
    noff = lambda ps: repr([{x: q[x] for x in q if x != 'off'} for q in ps])
    for m in (sc.MONO, sc.STEREO):
        ka, kb = pa.find_model(da, m.name), pa.find_model(db_, m.name)
        assert ka['blob_index'] == kb['blob_index'] and gl.blob(wa, ka['blob_index']) == gl.blob(wb, kb['blob_index'])
        assert noff(ka['params']) == noff(kb['params'])


def test_noise_composites_and_blobs(built_nk):
    """The key buffer reaches every core's second input, each knob every core, Listen the output's flag."""
    import patch_amp as pa
    import graph_lib as gl
    import model_blob as mb
    import key_listen as kl
    data, _ = pa.load_l6ia_from_any(str(built_nk[0] / "nk5.l6ia"))
    w = gl.e2_words(pa.get_entry_swapped(data, 5))
    b0 = gl.blob(w, 0)
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, 4))
    C = sc.NOISE_CORE
    want_io = {
        sc.NOISE: [(0, [], [0]), (0, [0], [1]), (it.TAP_ID, [], [1]), (sc.BIQUAD, [1], [1]), (sc.BIQUAD, [1], [1]),
                   (C, [0, 1], [0]), (sc.LEVEL, [0], [0]), (kl.LW_ID, [1], []), (0, [0], [])],
        sc.NOISE_ST: [(0, [], [0, 1]), (sc.SUM, [0, 1], [2]), (it.TAP_ID, [], [2]), (sc.BIQUAD, [2], [2]),
                      (sc.BIQUAD, [2], [2]), (C, [1, 2], [1]), (sc.LEVEL, [1], [1]), (0, [0], [3]), (0, [2], [4]),
                      (C, [3, 4], [3]), (sc.LEVEL, [3], [3]), (0, [3], [0]), (kl.LW_ID, [2], []), (0, [0, 1], [])]}
    # slot -> {(member type, pid)}: Threshold, Decay, Level, Key, Low Cut, High Cut, Listen
    want_wr = {1: (C, 0), 2: (C, 1), 3: (sc.LEVEL, 1), 4: (it.TAP_ID, 1), 5: (sc.BIQUAD, 2), 6: (sc.BIQUAD, 2), 7: (None, kl.PORT)}
    for m, io in want_io.items():
        k = pa.find_model(db, m.name)
        assert [(p['slot'], p['name']) for p in k['params']] == list(enumerate(
            ["Threshold", "Decay", "Level", "Key", "KeyLowCut", "KeyHighCut", "KeyListen"], 1))
        blob = gl.blob(w, k['blob_index'])
        t = gl.table(b0, blob[blob[2] + 1])
        assert [(r[6], gl.io(b0, r, 7), gl.io(b0, r, 9)) for r in t] == io
        x = mb.Blob.load(blob)
        assert not mb.stock_rules(x)
        got = {}
        for path, pid, kind, ops, slots in sc.writers_of(x):
            for s in slots:
                got.setdefault(s, []).append((t[path[0] - 1][6] if path[0] else None, pid))
        n = 2 if m is sc.NOISE_ST else 1
        assert got == {s: [v] * (n if s <= 3 else 1) for s, v in want_wr.items()}


def test_noise_core_keeps_the_key(stock):
    """Noise Gate's core in the simulator: it opens on input 2 (the key), not on the audio, and leaves the key buffer
    as it was (Key Listen and the stereo model's second core read it afterwards)."""
    import graph_lib as gl
    import noise_core_sim
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(stock)
    pm, dm = gl.ldr_view(gl.e2_words(sc.e2_payload(data)))
    r = noise_core_sim.run(pm, dm)
    assert len(r) == 3 and all(r.values()), r


# ---- NAM_KEY_COMP=1: Deluxe Comp Key and Stereo (docs/DCK_TEST1.md) ----
CK_ENV = {**NK_ENV, "NAM_KEY_COMP": "1"}


@pytest.fixture(scope="module")
def built_ck(built_nk):
    d = built_nk[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "ck3.l6ia", env=CK_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "ck3.l6ia", d / "ck4.l6ia", env=CK_ENV)
    log_g = run(FLOOR / "stage_sidechain.py", "--graphs", d / "ck4.l6ia", d / "ck5.l6ia", env=CK_ENV)
    return d, log_sc, log_main, log_g


def walk(b0, comp, key=None, ports=()):
    """What a composite computes, as text: each member in order on its buffers. A member with an enable runs when its
    root port says so (ports: the ones that are 1). key: InputTap's signal (None = Self: the buffer stays).
    -> ([outputs], what ListenWrite reads)."""
    import graph_lib as gl
    import key_listen as kl
    buf, out, heard = {}, None, None
    names = {sc.ABS: "abs", sc.MAX: "max", sc.BIQUAD: "eq", sc.SUM: "mix", sc.COMP_CORE: "comp", sc.LEVEL: "level", 0: ""}
    for r in gl.table(b0, comp):
        i, o = gl.io(b0, r, 7), gl.io(b0, r, 9)
        if r[1]:
            word = sc.port_of(b0, r)
            if (word >> 1 in ports) == bool(word & 1):
                continue
        if r[4] == 4:
            buf.update(zip(o, ("L", "R")))
        elif r[4] == 8:
            out = [buf[k] for k in i]
        elif r[6] == it.TAP_ID:
            buf[o[0]] = key or buf[o[0]]
        elif r[6] == kl.LW_ID:
            heard = buf[i[0]]
        else:
            a = ",".join(buf[k] for k in i)
            buf[o[0]] = f"{names[r[6]]}({a})" if r[6] else a
    return out, heard


def test_deluxe_comp_layouts():
    """A new member 1 makes the raw key buffer; ListenWrite right after the key filters; 7 stock knobs, so Key 8 ..
    Listen 11; Key Listen on the first free root port."""
    a, b = sc.Layout(True, True, model=sc.COMP), sc.Layout(True, True, model=sc.COMP_ST)
    assert a.plan == [0, "pre", "tap", "filter", "filter", "lw", 1, 2, 3, 4, 5, 6, 7]
    assert b.plan == [0, "pre", "tap", "filter", "filter", "lw", 2, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20]
    assert a.dropped == set() and b.dropped == {2, 4, 5} and a.lw_member == b.lw_member == 5
    assert (a.cost, b.cost) == (275, 397) and a.port == b.port == 2
    assert a.n_par == b.n_par == a.listen_slot == b.listen_slot == 11 and a.key_slot == 8
    assert (sc.COMP.pid, sc.COMP_ST.pid) == (435, 436) and sc.Layout(True, True).port == 0     # fixed: presets name them
    assert all(m.pid in sc.RECLAIM for m in (sc.COMP, sc.COMP_ST))


def test_reclaimed_ids_are_safe(stock):
    """RECLAIM's stock models: in Table 1 under that id, shown by a Legacy folder only, which loses just those two; and
    the id in no compare of the code (cmp with the id, or a range test: subtract a base, compare with a count)."""
    import patch_amp as pa
    import stage_main as sm
    capstone = pytest.importorskip("capstone")
    data, _ = pa.load_l6ia_from_any(stock)
    im, db = sm.Image(pa.get_entry_swapped(data, 0)), pa.parse_entry3_full(pa.get_entry_swapped(data, 4))
    rows = [struct.unpack('<IHHI', im.rd(im.u32(sm.TAB1_BASE_PTRS[0]) + 12 * i, 12)) for i in range(823)]
    lays = [sc.Layout(True, False, model=m) for m in (sc.MONO, sc.COMP, sc.COMP_ST)]

    def menus():
        out = {}
        for idx in range(pa.E0_BLIST_SLOTS):
            lp, lc = im.u32(sm.BLIST_PTR_TAB + 4 * idx), im.u32(sm.BLIST_CNT_TAB + 4 * idx)
            out[idx] = [im.rd(lp + 48 * k + 14, 26).split(b'\0')[0].decode('latin1') for k in range(lc if lp else 0)]
        return out
    was = menus()
    assert sc.reclaimed(im, sm, db, rows, lays[:1]) == [] and menus() == was
    assert sc.reclaimed(im, sm, db, rows, lays) == [435, 436] == sc.gone_ids(lays)
    heard = [sc.Layout(True, True, model=m) for m in (sc.MONO, sc.COMP, sc.COMP_ST)]
    assert sc.gone_ids(heard) == [435, 436] and sc.gone_ids(heard[:1]) == []                   # (Key Listen takes no block)
    now = menus()
    assert [i for i in was if was[i] != now[i]] == [4 * 3 + 2]                                 # Dynamics -> Legacy
    assert was[14] == ["Tube Comp", "Red Comp", "Blue Comp", "Blue Comp Treb", "Vetta Comp", "Vetta Juice", "Boost Comp"]
    assert now[14] == [x for x in was[14] if not x.startswith("Vetta")]
    im = sm.Image(pa.get_entry_swapped(data, 0))                                               # and the later models' ten
    rows = [struct.unpack('<IHHI', im.rd(im.u32(sm.TAB1_BASE_PTRS[0]) + 12 * i, 12)) for i in range(823)]
    lays += [sc.Layout(True, True, model=m, pairs=True) for m in sc.ENVF + AH_MODELS + RK_MODELS + B3_MODELS + OD_MODELS + DF_MODELS + SD_MODELS]
    assert sorted(sc.reclaimed(im, sm, db, rows, lays)) == sorted([*sc.RECLAIM, *sc.HIDDEN])   # (HIDDEN's: in no menu)
    now = menus()
    assert [i for i in was if was[i] != now[i]] == [4 * 2 + 2, 4 * 3 + 2, 4 * 5 + 2, 4 * 9 + 2]    # + Distortion, Modulation, Filter
    assert sorted(set(was[10]) - set(now[10])) == [
        "Buzz Saw", "Classic Dist", "Colordrive", "Facial Fuzz", "Fuzz Pi", "Heavy Dist", "Jet Fuzz", "Jumbo Fuzz",
        "L6 Distortion", "L6 Drive", "Octave Fuzz", "Overdrive", "Screamer", "Tube Drive"]
    assert len(now[10]) == len(was[10]) - 14
    assert set(was[22]) - set(now[22]) == {"80A Flanger", "AC Flanger", "Analog Chorus", "Analog Flanger", "Barberpole", "Bias Tremolo"}
    assert len(now[22]) == len(was[22]) - 6
    assert now[14] == ["Boost Comp"]                                                           # (Autoswell, Horizon Gate)
    assert set(was[38]) - set(now[38]) == {"Q Filter", "Seeker", "Tron Up", "Tron Down", "Voice Box", "V Tron"}
    assert now[38] == ["Obi Wah", "Throbber", "Slow Filter", "Spin Cycle", "Comet Trails"]
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
    md.skipdata = True
    for _, p, n, va, _ in im.segs:
        lo = 0x2807BDC0 - va if va == 0x28000000 else 0            # (seg2 starts with the unused copy of Entry 2)
        last, less = {}, {}
        for i in md.disasm(bytes(im.b[p + lo:p + n]), va + lo):
            nums = i.op_str.rsplit("#", 1)
            val = int(nums[1], 0) if len(nums) == 2 and nums[1].replace("x", "0").isalnum() and nums[1][:1].isdigit() else None
            if i.mnemonic in ("movw", "mov.w"):
                last[i.op_str.split(",")[0]] = (i.address, val)
            elif i.mnemonic.startswith("sub") and val and i.op_str.count(",") == 2:
                less[i.op_str.split(",")[0]] = (i.address, val)
            elif i.mnemonic.startswith("cmp"):
                at, base = less.get(i.op_str.split(",")[0], (0, 0))
                if val is not None and i.address - at <= 12 and base >= 256 and val < 64:     # (a family of ids)
                    assert not [p_ for p_ in (*sc.RECLAIM, *sc.HIDDEN) if base <= p_ <= base + val], f"{i.address:#x}: {base} + {i.op_str}"
                regs = [last.get(x.strip(), (0, None)) for x in i.op_str.split(",")]
                near = [v for at, v in regs if i.address - at <= 12]
                assert not {val, *near} & {*sc.RECLAIM, *sc.HIDDEN}, f"{i.address:#x} {i.mnemonic} {i.op_str}"


def test_deluxe_comp_stage_and_check(built_ck):
    d, log_sc, log_main, log_g = built_ck
    assert "'Deluxe Comp Key' (HD2_CompressorDeluxeCompKeyMono)" in log_sc and "'Deluxe Comp Key Stereo'" in log_sc
    assert "preset id 435, DSP cost 275" in log_main and "preset id 436, DSP cost 397" in log_main and "6 items" in log_main
    assert "stock Legacy models on preset ids [435, 436] removed" in log_main
    import patch_amp as pa
    import listen_table_arm as lt
    rows = lt.build([("", 382, 8), ("", 518, 8), ("", 381, 6), ("", 605, 6), ("", 435, 10), ("", 436, 10)])[0]
    e0 = pa.get_entry_swapped(pa.load_l6ia_from_any(str(d / "ck5.l6ia"))[0], 0)
    assert e0.count(rows) == 1                                                                 # the guards' table
    out = run(FLOOR / "stage_sidechain.py", "--check", d / "ck5.l6ia", env=CK_ENV)
    assert "'Deluxe Comp Key' on composite" in out and "preset id 435" in out and "preset id 436" in out


def test_deluxe_comp_only_adds(built_ck):
    """Against the Noise Gate Key build: no DSP code (Entry 2 the same); the four gates as they were."""
    import patch_amp as pa
    import graph_lib as gl
    d = built_ck[0]
    a, _ = pa.load_l6ia_from_any(str(d / "nk5.l6ia"))
    b, _ = pa.load_l6ia_from_any(str(d / "ck5.l6ia"))
    assert [k for k in range(16) if pa.get_entry_swapped(a, k) != pa.get_entry_swapped(b, k)] == [0, 4, 5]
    wa, wb = gl.e2_words(pa.get_entry_swapped(a, 5)), gl.e2_words(pa.get_entry_swapped(b, 5))
    da, db_ = pa.parse_entry3_full(pa.get_entry_swapped(a, 4)), pa.parse_entry3_full(pa.get_entry_swapped(b, 4))
    noff = lambda ps: repr([{x: q[x] for x in q if x != 'off'} for q in ps])
    for m in (sc.MONO, sc.STEREO, sc.NOISE, sc.NOISE_ST):
        ka, kb = pa.find_model(da, m.name), pa.find_model(db_, m.name)
        assert ka['blob_index'] == kb['blob_index'] and gl.blob(wa, ka['blob_index']) == gl.blob(wb, kb['blob_index'])
        assert noff(ka['params']) == noff(kb['params'])


def test_deluxe_comp_signal_path(built_ck):
    """What reaches the compressor: with a key, only the filtered key's level; with Self, the block's own signal, as
    the stock block. Key Listen hears the filtered key before the rectifier. Every stock knob reaches the same
    member types as in the stock blob."""
    import patch_amp as pa
    import graph_lib as gl
    import model_blob as mb
    data, _ = pa.load_l6ia_from_any(str(built_ck[0] / "ck5.l6ia"))
    w = gl.e2_words(pa.get_entry_swapped(data, 5))
    b0 = gl.blob(w, 0)
    db = pa.parse_entry3_full(pa.get_entry_swapped(data, 4))
    comp = lambda name: (lambda b: b[b[2] + 1])(gl.blob(w, pa.find_model(db, name)['blob_index']))
    out = lambda x, det: f"level(mix({x},comp({x},abs(eq(eq({det}))))))"
    a, b = comp(sc.COMP.name), comp(sc.COMP_ST.name)
    assert walk(b0, sc.COMP.comp) == (["level(mix(L,comp(L,abs(L))))"], None)                  # stock
    assert walk(b0, sc.COMP_ST.comp)[0] == [f"level(mix({x},comp({x},max(abs(L),abs(R)))))" for x in "LR"]
    assert walk(b0, a, "KEY", {2}) == ([out("L", "KEY")], "eq(eq(KEY))")
    assert walk(b0, a, None, {2}) == ([out("L", "L")], "eq(eq(L))")
    assert walk(b0, b, "KEY", {2}) == ([out("L", "KEY"), out("R", "KEY")], "eq(eq(KEY))")
    assert walk(b0, b, None, {2}) == ([out("L", "mix(L,R)"), out("R", "mix(L,R)")], "eq(eq(mix(L,R)))")
    assert walk(b0, a, "KEY")[1] is walk(b0, b, "KEY")[1] is None                              # Key Listen Off
    for m in (sc.COMP, sc.COMP_ST):
        got = []
        for name in (m.src, m.name):
            blob = gl.blob(w, pa.find_model(db, name)['blob_index'])
            t, x = gl.table(b0, blob[blob[2] + 1]), mb.Blob.load(blob)
            assert not mb.stock_rules(x)
            got.append(sorted((s, t[p[0] - 1][6] if p[0] else -1, pid) for p, pid, _, _, ss in sc.writers_of(x) for s in ss if s <= 7))
        assert got[0] == got[1] and {s for s, _, _ in got[0]}, m.name
        assert [p['name'] for p in pa.find_model(db, m.name)['params']][7:] == ["Key", "KeyLowCut", "KeyHighCut", "KeyListen"]


def test_rectifier_in_place(stock):
    """The stock |x| member (0x239d) run on its own input buffer, as the new composites use it."""
    import graph_lib as gl
    import noise_core_sim as ns
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(stock)
    pm, dm = gl.ldr_view(gl.e2_words(sc.e2_payload(data)))
    x = [(-1) ** k * (k + 1) / 20 for k in range(16)]
    assert ns.member(pm, dm, sc.ABS, x) == pytest.approx([abs(v) for v in x], abs=1e-6)


# ---- NAM_KEY_PAIRS=1: the two-sided key and its 14-item list (key_tap.py, stage_sidechain.Pairs; docs/SKP_TEST1.md)
KP_ENV = {**CK_ENV, "NAM_KEY_PAIRS": "1"}
KP_MODELS = [sc.MONO, sc.STEREO, sc.NOISE, sc.NOISE_ST, sc.COMP, sc.COMP_ST]


@pytest.fixture(scope="module")
def built_kp(built_ck):
    d = built_ck[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "kp3.l6ia", env=KP_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "kp3.l6ia", d / "kp4.l6ia", env=KP_ENV)
    log_g = run(FLOOR / "stage_sidechain.py", "--graphs", d / "kp4.l6ia", d / "kp5.l6ia", env=KP_ENV)
    return d, log_sc, log_main, log_g


def test_pair_list_is_fixed():
    """The owner's list (2026-12-25). Presets store the number: it only ever grows at its end."""
    import key_tap as kt
    assert kt.KEYS[:14] == ["Self", "Guitar", "Aux", "Mic", "Return 1", "Return 2", "Return 3", "Return 4",
                            "Return 1-2", "Return 3-4", "USB 1-2", "USB 3-4", "USB 5-6", "USB 7-8"]
    left, right = kt.MAPS["L"], kt.MAPS["R"]
    assert kt.KEYS[:8] == it.KEYS[:8] and all(left[k] == right[k] == it.MAP[k] for k in range(1, 8))
    single = {n: it.MAP[k] for k, n in enumerate(it.KEYS) if k}
    for k, name in enumerate(kt.KEYS[8:14], 8):                       # each half = that single input's channel
        kind, (a, b) = name.split()[0], name.split()[1].split("-")
        assert (left[k], right[k]) == (single[f"{kind} {a}"], single[f"{kind} {b}"]), name


def test_key_tap_fits_its_regions():
    import key_tap as kt
    _, syms, code, (na, nb) = kt.assemble()
    assert na <= it.A_HI - it.A_LO and nb <= it.B_HI - it.B_LO
    assert all(it.A_LO <= a < it.A_HI or it.B_LO <= a < it.B_HI for a in code)
    rows = kt.rows()
    assert rows[it.TAP_REC] == it.NEW_REC[:5] + [syms["TAPL"]] + it.NEW_REC[6:]
    assert rows[it.TAIL_REC] == [it.TAIL_ID] + it.NEW_REC[1:5] + [syms["TAPR"]] + it.NEW_REC[6:]


@pytest.mark.parametrize("old,new", [
    ("TAPR:   R4 = 1;", "TAPR:   R4 = 0;"),                           # the right tap plays the left half
    ("TAPL:   R4 = 0;", "TAPL:   R4 = 1;"),                           # and the other way round
    ("R2 = R2 + R2;               // a pair", "R2 = PASS R2;               // a pair"),
    ("IF LE RTS (LR);", "IF LT RTS (LR);"),                           # Self plays zeros
    ("R3 = 27;", "R3 = 28;"),                                         # Guitar from the wrong link channel
    ("LCNTR = 16", "LCNTR = 15"),
])
def test_key_tap_simulator_catches(stock, monkeypatch, old, new):
    import graph_lib as gl
    import key_tap as kt
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(stock)
    pm, dm = gl.ldr_view(gl.e2_words(sc.e2_payload(data)))
    assert kt.SRC.count(old) == 1
    monkeypatch.setattr(kt, "SRC", kt.SRC.replace(old, new))
    _, _, code, _ = kt.assemble()
    fails, _, _ = kt.simulate({**pm, **code}, dm)
    assert fails, f"{old!r} -> {new!r} not caught"


def test_pair_layouts():
    """Two taps on neighbouring paths; one filter pair for a summed key, one per side for Deluxe Comp Stereo; every
    stock member kept, in order; the knobs where they were."""
    def lay(m, pairs=True):
        return sc.Layout(True, True, True, m, pairs)
    assert [lay(m).cost for m in KP_MODELS] == [250, 353, 285, 325, 320, 497]
    for m in KP_MODELS:
        x, was = lay(m), lay(m, False)
        assert x.tap_paths == [4, 5] and x.types[3:5] == [it.TAP_ID, it.TAIL_ID] and x.dropped == set()
        assert x.filter_paths == ([[6, 8], [7, 9]] if m is sc.COMP_ST else [[7], [8]])
        assert (x.key_slot, x.n_par, x.listen_slot, x.port) == (was.key_slot, was.n_par, was.listen_slot, was.port)
        assert [f[1:] for f in x.filters] == [f[1:] for f in was.filters]
    with pytest.raises(AssertionError):
        sc.Layout(True, False, model=sc.MONO, pairs=True)


def test_pairs_need_key_listen(built_kp):
    d = built_kp[0]
    r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), str(d / "s2.l6ia"), str(d / "x.l6ia")],
                       capture_output=True, text=True, env={**os.environ, "NAM_SIDECHAIN": "1", "NAM_KEY_FILTERS": "1",
                                                            "NAM_KEY_PAIRS": "1"})
    assert r.returncode and "NAM_KEY_PAIRS=1 needs NAM_KEY_LISTEN=1" in r.stdout + r.stderr


def test_pair_stage_and_check(built_kp):
    d, log_sc, log_main, _ = built_kp
    assert "simulator PASS (both taps" in log_sc and "14 keys: Self, Guitar, Aux, Mic, Return 1" in log_sc
    for pid, cost in ((382, 250), (518, 353), (381, 285), (605, 325), (435, 320), (436, 497)):
        assert f"preset id {pid}, DSP cost {cost}" in log_main, pid
    assert "preset id 436" in run(FLOOR / "stage_sidechain.py", "--check", d / "kp5.l6ia", env=KP_ENV)
    r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), "--check", str(d / "kp5.l6ia")],
                       capture_output=True, text=True, env={**os.environ, **CK_ENV})
    assert r.returncode                                                # the other list's checks refuse this image


def test_pair_signal_paths(built_kp):
    """What each detector hears: a pair (kL left, kR right), a single source (K), Self; and what Key Listen plays."""
    import graph_lib as gl
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(str(built_kp[0] / "kp5.l6ia"))
    w = gl.e2_words(pa.get_entry_swapped(data, 5))
    b0, db = gl.blob(w, 0), pa.parse_entry3_full(pa.get_entry_swapped(data, 4))
    comp = {m: (lambda b: b[b[2] + 1])(gl.blob(w, pa.find_model(db, m.name)['blob_index'])) for m in KP_MODELS}
    pair = {"L": "kL", "R": "kR"}
    eq = lambda x: f"eq(eq({x}))"
    for m in (sc.MONO, sc.STEREO, sc.NOISE, sc.NOISE_ST):              # one detector signal: the two sides' mix
        sides = "L" if m.n_buf == 2 else "LR"
        gate = lambda key: [f"level({hex(m.core)}({x},{key}))" for x in sides]
        own = "L" if sides == "L" else "mix(L,R)"
        assert sc.walk(b0, m.comp)[0] == gate(own), m.name             # stock
        for key, hears in ((pair, "mix(kL,kR)"), ("K", "K"), (None, own)):
            assert sc.walk(b0, comp[m], key, {0}) == (gate(eq(hears)), eq(hears)), (m.name, key)
            assert sc.walk(b0, comp[m], key) == (gate(eq(hears)), None)
    dc = lambda x, det: f"level(mix({x},comp({x},{det})))"
    for key, hears in ((pair, "mix(kL,kR)"), ("K", "K"), (None, "L")):
        assert sc.walk(b0, comp[sc.COMP], key, {2}) == ([dc("L", f"abs({eq(hears)})")], eq(hears))
    for key, (a, b) in ((pair, ("kL", "kR")), ("K", "KK"), (None, "LR")):   # Stereo: the louder side, as stock
        out, heard = sc.walk(b0, comp[sc.COMP_ST], key, {2})
        assert out in [[dc(x, f"max(abs({eq(p)}),abs({eq(q)}))") for x in "LR"] for p, q in ((a, b), (b, a))]
        assert heard in (eq(a) if a == b else f"mix({eq(a)},{eq(b)})", f"mix({eq(b)},{eq(a)})")
        assert sc.walk(b0, comp[sc.COMP_ST], key)[1] is None


def test_pair_knobs(built_kp):
    """Key writes both taps, each cut every filter of its kind; the stock knobs reach the same member types."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(str(built_kp[0] / "kp5.l6ia"))
    w = gl.e2_words(pa.get_entry_swapped(data, 5))
    b0, db = gl.blob(w, 0), pa.parse_entry3_full(pa.get_entry_swapped(data, 4))
    for m in KP_MODELS:
        got, n = [], sc.Layout(True, True, model=m).key_slot
        for name in (m.src, m.name):
            blob = gl.blob(w, pa.find_model(db, name)['blob_index'])
            t, x = gl.table(b0, blob[blob[2] + 1]), mb.Blob.load(blob)
            assert not mb.stock_rules(x)
            got.append(sorted((s, t[p[0] - 1][6] if p[0] else -1, pid) for p, pid, _, _, ss in sc.writers_of(x) for s in ss))
        new = [g for g in got[1] if g not in got[0]]
        each = 2 if m is sc.COMP_ST else 1
        assert [g for g in got[1] if g[0] < n] == got[0], m.name
        assert new == [(n, it.TAP_ID, 1), (n, it.TAIL_ID, 1)] + [(n + 1, sc.BIQUAD, 2)] * each + \
            [(n + 2, sc.BIQUAD, 2)] * each + [(n + 3, -1, sc.Layout(True, True, model=m).port)], m.name
        keys = pa.find_model(db, m.name)['params'][n - 1 + 0]
        assert keys['name'] == "Key"


def test_stock_mix_over_its_first_input(stock):
    """The stock mix (0x89) writing over its first input, as the taps' mix does: every sample a / 2 + b / 2."""
    import graph_lib as gl
    import noise_core_sim as ns
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(stock)
    pm, dm = gl.ldr_view(gl.e2_words(sc.e2_payload(data)))
    a, b = [(k + 1) / 20 for k in range(16)], [(-1) ** k * k / 7 for k in range(16)]
    got = ns.member(pm, dm, sc.SUM, a + b, words=[0.5] * 4)
    assert got == pytest.approx([(x + y) / 2 for x, y in zip(a, b)] + b, abs=1e-6)


# ---- NAM_KEY_ENVF=1: Mutant Filter, Mystery Filter and Autofilter Key (docs/EFK_TEST1.md)
EF_ENV = {**KP_ENV, "NAM_KEY_ENVF": "1", "NAM_TABLES_SDRAM": "1"}


@pytest.fixture(scope="module")
def built_ef(built_kp):
    d = built_kp[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "ef3.l6ia", env=EF_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "ef3.l6ia", d / "ef4.l6ia", env=EF_ENV)
    log_g = run(FLOOR / "stage_sidechain.py", "--graphs", d / "ef4.l6ia", d / "ef5.l6ia", env=EF_ENV)
    return d, log_sc, log_main, log_g


def ef_parts(path):
    import graph_lib as gl
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(str(path))
    w = gl.e2_words(pa.get_entry_swapped(data, 5))
    return data, w, gl.blob(w, 0), pa.parse_entry3_full(pa.get_entry_swapped(data, 4))


def test_filter_models():
    """Preset ids are fixed: presets name them. Key, the cuts and Listen follow the 7 or 11 stock knobs."""
    lays = [sc.Layout(True, True, True, m, True) for m in sc.ENVF]
    assert [(m.pid, m.src_pid, m.display) for m in sc.ENVF] == [
        (449, 137, "Mutant Filter Key"), (450, 139, "Mutant Filter Key Stereo"), (442, 138, "Mystery Filter Key"),
        (443, 140, "Mystery Filter Key Stereo"), (451, 300, "Autofilter Key"), (452, 301, "Autofilter Key Stereo")]
    assert [x.cost for x in lays] == [324, 463, 326, 461, 425, 625]
    assert [(x.key_slot, x.listen_slot, x.n_par) for x in lays] == [(8, 11, 11)] * 4 + [(12, 15, 15)] * 2
    assert all(x.model.cat == 9 and x.dropped == set() and x.port == 0 for x in lays) and sc.MONO.cat == 3
    assert [(c, len(x)) for c, x in sc.folders([sc.Layout(True, True, model=sc.MONO)] + lays)] == [(3, 1), (9, 6)]
    assert sc.extra_table_bytes(lays) == 6 * 92 and sc.extra_table_bytes([sc.Layout(True, True, model=sc.COMP)]) == 0
    with pytest.raises(AssertionError):
        sc.Layout(True, True, model=sc.ENVF[0])                        # the two-sided key only


def test_filter_listen_rows():
    """The guards' table names each filter's Listen value (slot - 1)."""
    out = run("-c", f"import sys; sys.path.insert(0, {str(FLOOR)!r}); import listen_table_arm as lt; print(lt.MODELS)",
              env=EF_ENV)
    rows = {(n, p): i for n, p, i in eval(out)}
    for m in KP_MODELS + sc.ENVF:
        assert rows.pop((m.name, m.pid)) == sc.Layout(True, True, model=m, pairs=True).listen_slot - 1, m.name
    assert not rows


def test_filter_stage_and_check(built_ef):
    d, log_sc, log_main, _ = built_ef
    for pid, cost in ((449, 324), (450, 463), (442, 326), (443, 461), (451, 425), (452, 625)):
        assert f"preset id {pid}, DSP cost {cost}" in log_main, pid
    assert "subcategory 3 of category 3, 6 items" in log_main and "subcategory 3 of category 9, 6 items" in log_main
    assert "'Autofilter Key' for preset ids" not in log_main                                    # (no NAM_KEY_TITLE here)
    assert "preset id 452" in run(FLOOR / "stage_sidechain.py", "--check", d / "ef5.l6ia", env=EF_ENV)


def test_filter_names_follow_the_real_ones(built_ef):
    """NAM_NAMES=real_names.csv: with the Floor's setting on Real the stock Mutant Filter reads "Mu-Tron III", so the Sidechain
    one does too, in the list and in its title; the Autofilter has no real name. The image itself has Line 6's names."""
    import model_names as mn
    import patch_amp as pa
    import stage_main as sm
    d = built_ef[0]
    env = {**EF_ENV, "NAM_KEY_TITLE": "1", "NAM_NAMES": str(ROOT / "helix-floor" / "names" / "real_names.csv")}
    log = run(FLOOR / "stage_main.py", d / "ef3.l6ia", d / "ef6.l6ia", env=env)
    for text in ("'Mutant Filter Key' for preset ids [449, 450]", "'Autofilter Key' for preset ids [451, 452]",
                 "with the second set of names 'Mu-Tron III Key' for 449, 'Mu-Tron III Key' for 450",
                 "'Korg A3 Key' for 442, 'Korg A3 Key' for 443"):
        assert text in log, text
    assert "'Autofilter Key' for 451" not in log
    for path, want in (("ef4.l6ia", ["Mutant Filter Key", "Mutant Filter Key Stereo", "Mystery Filter Key",
                                     "Mystery Filter Key Stereo", "Autofilter Key", "Autofilter Key Stereo"]),
                       ("ef6.l6ia", ["Mutant Filter", "Mutant Filter St", "Mystery Filter", "Mystery Filt St", "Autofilter",
                                     "Autofilter St"])):
        data = pa.load_l6ia_from_any(str(d / path))[0]
        im = sm.Image(pa.get_entry_swapped(data, 0))
        lp, lc = im.u32(sm.BLIST_PTR_TAB + 4 * 39), im.u32(sm.BLIST_CNT_TAB + 4 * 39)
        assert [im.rd(lp + 48 * k + 14, 26).split(b"\0")[0].decode() for k in range(lc)] == want
        assert sm.TABLES_HOME <= lp < sm.E2_COPY[1]
        nis = [im.u32(lp + 48 * k + 4) for k in range(lc)]
        shorts = [im.rd(im.u32(sm.TAB2_BASE_PTR) + 44 * i + 4, 16) for n in nis for i in range(900)
                  if im.u32(im.u32(sm.TAB2_BASE_PTR) + 44 * i) == n]
    # the pack: ordered, and for each of ours the names the image has now and the real one
    pack = [mn.RECORD.unpack(im.rd(mn.PACK + mn.RECORD.size * k, mn.RECORD.size)) for k in range(im.u32(mn.HOME + mn.HEAD_COUNT))]
    assert [r[0] for r in pack] == sorted({r[0] for r in pack})
    have = {r[0]: r[1:] for r in pack}
    real = ["Mu-Tron III", "Mu-Tron III St", "Korg A3", "Korg A3 Stereo", None, None]
    for k, (n, name) in enumerate(zip(nis, real)):
        assert (n in have) == (name is not None)
        if name:
            assert have[n] == (name.encode().ljust(16, b"\0"), shorts[k], im.rd(lp + 48 * k + 14, 26)), name


def test_filters_only_add(built_ef):
    """Against the SKP build: no DSP code; the six blocks before them as they were."""
    import graph_lib as gl
    import patch_amp as pa
    d = built_ef[0]
    a, wa, _, da = ef_parts(d / "kp5.l6ia")
    b, wb, _, db_ = ef_parts(d / "ef5.l6ia")
    assert [k for k in range(16) if pa.get_entry_swapped(a, k) != pa.get_entry_swapped(b, k)] == [0, 4, 5]
    for m in KP_MODELS:
        ka, kb = pa.find_model(da, m.name), pa.find_model(db_, m.name)
        assert ka['blob_index'] == kb['blob_index'] and gl.blob(wa, ka['blob_index']) == gl.blob(wb, kb['blob_index'])


def test_filter_signal_paths(built_ef):
    """The envelope follows the filtered key (mono: the sides' mix; stereo: the larger of the two, as stock); the
    filter works on the block's own signal; with Self all is stock but for the key filters."""
    import graph_lib as gl
    import patch_amp as pa
    _, w, b0, db = ef_parts(built_ef[0] / "ef5.l6ia")
    eq = lambda x: f"eq(eq({x}))"
    for m in sc.ENVF:
        blob = gl.blob(w, pa.find_model(db, m.name)['blob_index'])
        comp, st = blob[blob[2] + 1], m.folder
        stock = sc.walk(b0, m.comp)[0]
        env = lambda x: f"0x40d(0x81c({x}))"
        own = env("max(L,R)") if st else env("L")
        assert len(stock) == 1 + st and all(own in x for x in stock)
        for key in ({"L": "kL", "R": "kR"}, "K", None):
            a, b = (key["L"], key["R"]) if isinstance(key, dict) else (key, key) if key else ("L", "R")
            if st:
                det, hear = f"max({eq(a)},{eq(b)})", eq(a) if a == b else f"mix({eq(a)},{eq(b)})"
            else:
                det = hear = eq(f"mix({a},{b})" if isinstance(key, dict) else key or "L")
            want = [x.replace(own, env(det)) for x in stock]
            assert sc.walk(b0, comp, key, {0}) == (want, hear), (m.name, key)
            assert sc.walk(b0, comp, key) == (want, None)
            assert all(x.count("k") + x.count("K") == 0 for x in [y.replace(env(det), "") for y in want]), m.name


def test_filter_knobs(built_ef):
    """Every stock knob reaches the same member types as in the stock block; Key both taps; the cuts their filters."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    _, w, b0, db = ef_parts(built_ef[0] / "ef5.l6ia")
    for m in sc.ENVF:
        got, n = [], m.n_src + 1
        for name in (m.src, m.name):
            blob = gl.blob(w, pa.find_model(db, name)['blob_index'])
            t, x = gl.table(b0, blob[blob[2] + 1]), mb.Blob.load(blob)
            assert not mb.stock_rules(x)
            got.append(sorted((s, t[p[0] - 1][6] if p[0] else -1, pid) for p, pid, _, _, ss in sc.writers_of(x) for s in ss))
        assert [g for g in got[1] if g[0] < n] == got[0] and got[0], m.name
        assert [g for g in got[1] if g[0] >= n] == [(n, it.TAP_ID, 1), (n, it.TAIL_ID, 1)] + \
            [(n + 1, sc.BIQUAD, 2)] * (1 + m.folder) + [(n + 2, sc.BIQUAD, 2)] * (1 + m.folder) + [(n + 3, -1, 0)], m.name
        names = [p['name'] for p in pa.find_model(db, m.name)['params']]
        assert names[m.n_src:] == ["Key", "KeyLowCut", "KeyHighCut", "KeyListen"] and len(set(names)) == len(names)


# ---- NAM_KEY_SWELL=1 and NAM_KEY_HORIZON=1: Autoswell and Horizon Gate Key (docs/AHK_TEST1.md)
AH_ENV = {**EF_ENV, "NAM_KEY_SWELL": "1", "NAM_KEY_HORIZON": "1"}
AH_MODELS = [sc.SWELL, sc.SWELL_ST, sc.HORIZON, sc.HORIZON_ST]


@pytest.fixture(scope="module")
def built_ah(built_kp):
    d = built_kp[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "ah3.l6ia", env=AH_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "ah3.l6ia", d / "ah4.l6ia", env=AH_ENV)
    run(FLOOR / "stage_sidechain.py", "--graphs", d / "ah4.l6ia", d / "ah5.l6ia", env=AH_ENV)
    return d, log_sc, log_main


def test_swell_horizon_models():
    """Preset ids are fixed: presets name them."""
    lays = [sc.Layout(True, True, True, m, True) for m in AH_MODELS]
    assert [(m.pid, m.src_pid, m.display) for m in AH_MODELS] == [
        (415, 361, "Autoswell Key"), (416, 362, "Autoswell Key Stereo"),
        (430, 597, "Horizon Gate Key"), (433, 598, "Horizon Gate Key Stereo")]
    assert [x.cost for x in lays] == [325, 415, 445, 700]
    assert [(x.key_slot, x.listen_slot, x.n_par, x.port) for x in lays] == [(7, 10, 10, 4), (7, 10, 10, 0), (5, 8, 8, 0), (5, 8, 8, 0)]
    assert all(x.model.cat == 3 and x.dropped == set() for x in lays) and sc.extra_table_bytes(lays) == 4 * 92
    with pytest.raises(AssertionError):
        sc.Layout(True, True, model=sc.SWELL)                          # the two-sided key only


def test_swell_horizon_listen_rows():
    out = run("-c", f"import sys; sys.path.insert(0, {str(FLOOR)!r}); import listen_table_arm as lt; print(lt.MODELS)",
              env=AH_ENV)
    rows = {(n, p): i for n, p, i in eval(out)}
    for m in KP_MODELS + sc.ENVF + AH_MODELS:
        assert rows.pop((m.name, m.pid)) == sc.Layout(True, True, model=m, pairs=True).listen_slot - 1, m.name
    assert not rows


def test_swell_horizon_stage_and_check(built_ah):
    """All sixteen blocks are in their folders; no DSP code; the blocks of the SKP build as they were."""
    import graph_lib as gl
    import patch_amp as pa
    d, _, log = built_ah
    for pid, cost in ((415, 325), (416, 415), (430, 445), (433, 700)):
        assert f"preset id {pid}, DSP cost {cost}" in log, pid
    assert "subcategory 3 of category 3, 10 items" in log and "subcategory 3 of category 9, 6 items" in log
    assert "preset id 433" in run(FLOOR / "stage_sidechain.py", "--check", d / "ah5.l6ia", env=AH_ENV)
    a, wa, _, da = ef_parts(d / "kp5.l6ia")
    b, wb, _, db_ = ef_parts(d / "ah5.l6ia")
    assert [k for k in range(16) if pa.get_entry_swapped(a, k) != pa.get_entry_swapped(b, k)] == [0, 4, 5]
    for m in KP_MODELS:
        ka, kb = pa.find_model(da, m.name), pa.find_model(db_, m.name)
        assert ka['blob_index'] == kb['blob_index'] and gl.blob(wa, ka['blob_index']) == gl.blob(wb, kb['blob_index'])


def test_swell_horizon_signal_paths(built_ah):
    """Autoswell's gain and Horizon Gate's level meters follow the filtered key; the audio is the block's own. Mono:
    the sides' mix. Autoswell Stereo: L + R as stock. Horizon Gate Stereo: a chain per side, left key -> left chain."""
    import graph_lib as gl
    import patch_amp as pa
    _, w, b0, db = ef_parts(built_ah[0] / "ah5.l6ia")
    eq = lambda x: f"eq(eq({x}))"
    meter = lambda x: f"0x23a4(eq(eq(level({x}))))"
    for m in AH_MODELS:
        blob = gl.blob(w, pa.find_model(db, m.name)['blob_index'])
        comp, st, hz = blob[blob[2] + 1], m.folder, m in (sc.HORIZON, sc.HORIZON_ST)
        on = {0, 1, 2, 3} if m is sc.SWELL else set()                  # (its stock root ports, 1 by default)
        stock = sc.walk(b0, m.comp, ports=on)[0]
        for key in ({"L": "kL", "R": "kR"}, "K", None):
            a, b = (key["L"], key["R"]) if isinstance(key, dict) else (key, key) if key else ("L", "R")
            if st:
                hear = eq(a) if a == b else f"mix({eq(a)},{eq(b)})"
            else:
                hear = eq(f"mix({a},{b})" if isinstance(key, dict) else key or "L")
            if hz:
                own = [f"level(eq({x}))" for x in "LR"[:1 + st]]
                want, base = own + ([meter(eq(b)), meter(eq(a))] if st else [meter(hear)]), \
                    own + ([meter("R"), meter("L")] if st else [meter("L")])
            else:
                gain = lambda x: f"0x2717(eq({x}))"
                det = f"0x2391({eq(a)},{eq(b)})" if st else hear
                want = [f"level(0x233({x},{gain(det)}))" for x in "LR"[:1 + st]]
                base = [f"level(0x233({x},{gain('0x2391(L,R)' if st else 'L')}))" for x in "LR"[:1 + st]]
            assert stock == base, (m.name, stock)
            assert sc.walk(b0, comp, key, on | {m.ports}) == (want, hear), (m.name, key)
            assert sc.walk(b0, comp, key, on) == (want, None)


def test_swell_horizon_knobs(built_ah):
    """Every stock knob and meter reaches the same members as in the stock block (by type and by side); Key both taps;
    the cuts their filters."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    _, w, b0, db = ef_parts(built_ah[0] / "ah5.l6ia")
    for m in AH_MODELS:
        got, meters, n = [], [], m.n_src + 1
        lay = sc.Layout(True, True, True, m, True)
        back = {j + 1: k + 1 for k, j in enumerate(lay.member_move)}   # new path -> the stock one
        for name in (m.src, m.name):
            blob = gl.blob(w, pa.find_model(db, name)['blob_index'])
            t, x = gl.table(b0, blob[blob[2] + 1]), mb.Blob.load(blob)
            assert not mb.stock_rules(x)
            old = (lambda p: p) if name == m.src else (lambda p: back.get(p, p))
            got.append([(tuple(ss), old(p[0]) if p[0] else 0, t[p[0] - 1][6] if p[0] else -1, pid, ops)
                        for p, pid, _, ops, ss in sc.writers_of(x)])
            meters.append([old(x.value(x.pm[nd[0] + 1])[0]) for nd in gl.map_tables(x.pm)[0] if nd[3] == sc.READ_OP])
        assert got[1][:len(got[0])] == got[0] and got[0], m.name
        assert meters[0] == meters[1] == m.meters
        assert sorted((s[0], t, pid) for s, _, t, pid, _ in got[1][len(got[0]):]) == [(n, it.TAP_ID, 1), (n, it.TAIL_ID, 1)] + \
            [(n + 1, sc.BIQUAD, 2)] * (1 + m.folder) + [(n + 2, sc.BIQUAD, 2)] * (1 + m.folder) + [(n + 3, -1, m.ports)], m.name
        names = [p['name'] for p in pa.find_model(db, m.name)['params']]
        assert names[m.n_src:] == ["Key", "KeyLowCut", "KeyHighCut", "KeyListen"] and len(set(names)) == len(names)


# ---------------------------------------------------------------- NAM_KEY_ROCHESTER, NAM_KEY_KINKY (docs/RKK_TEST1.md),
# NAM_KEY_STUDIO, NAM_KEY_SQUEEZE (docs/LRS_TEST1.md): the compressors with tone filters before the detector
RK_ENV = {**AH_ENV, "NAM_KEY_ROCHESTER": "1", "NAM_KEY_KINKY": "1", "NAM_KEY_STUDIO": "1", "NAM_KEY_SQUEEZE": "1"}
RK_MODELS = [sc.ROCHESTER, sc.ROCHESTER_ST, sc.KINKY, sc.KINKY_ST, sc.STUDIO, sc.STUDIO_ST, sc.SQUEEZE, sc.SQUEEZE_ST]


@pytest.fixture(scope="module")
def built_rk(built_kp):
    d = built_kp[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "s2.l6ia", d / "rk3.l6ia", env=RK_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "rk3.l6ia", d / "rk4.l6ia", env=RK_ENV)
    run(FLOOR / "stage_sidechain.py", "--graphs", d / "rk4.l6ia", d / "rk5.l6ia", env=RK_ENV)
    return d, log_sc, log_main


def test_rk_filter_models():
    """Preset ids are fixed: presets name them."""
    lays = [sc.Layout(True, True, True, m, True) for m in RK_MODELS]
    assert [(m.pid, m.src_pid, m.display) for m in RK_MODELS] == [
        (420, 557, "Rochester Comp Key"), (421, 558, "Rochester Comp Key Stereo"),
        (418, 476, "Kinky Comp Key"), (419, 477, "Kinky Comp Key Stereo"),
        (422, 120, "LA Studio Comp Key"), (423, 125, "LA Studio Comp Key Stereo"),
        (424, 121, "Red Squeeze Key"), (425, 126, "Red Squeeze Key Stereo")]
    assert [x.cost for x in lays] == [595, 1100, 680, 1210, 723, 1280, 1042, 1423]
    assert [(x.key_slot, x.listen_slot, x.n_par, x.port) for x in lays] == [(9, 12, 12, 0)] * 2 + [(6, 9, 9, 0)] * 2 + \
        [(7, 10, 10, 0)] * 2 + [(4, 7, 7, 0)] * 2
    assert all(x.model.cat == 3 and x.dropped == set() for x in lays) and sc.extra_table_bytes(lays) == 8 * 92
    out = run("-c", f"import sys; sys.path.insert(0, {str(FLOOR)!r}); import listen_table_arm as lt; print(lt.MODELS)",
              env=RK_ENV)
    rows = {(n, p): i for n, p, i in eval(out)}
    for m in KP_MODELS + sc.ENVF + AH_MODELS + RK_MODELS:
        assert rows.pop((m.name, m.pid)) == sc.Layout(True, True, model=m, pairs=True).listen_slot - 1, m.name
    assert not rows


def test_rk_stage_and_filter_names(built_rk):
    """All twenty-four blocks are in their folders; no DSP code; the blocks of the SKP build as they were."""
    import graph_lib as gl
    import patch_amp as pa
    d, _, log = built_rk
    for pid, cost in ((420, 595), (421, 1100), (418, 680), (419, 1210), (422, 723), (423, 1280), (424, 1042), (425, 1423)):
        assert f"preset id {pid}, DSP cost {cost}" in log, pid
    assert "subcategory 3 of category 3, 18 items" in log and "subcategory 3 of category 9, 6 items" in log
    assert "preset id 425" in run(FLOOR / "stage_sidechain.py", "--check", d / "rk5.l6ia", env=RK_ENV)
    a, wa, _, da = ef_parts(d / "kp5.l6ia")
    b, wb, _, db_ = ef_parts(d / "rk5.l6ia")
    assert [k for k in range(16) if pa.get_entry_swapped(a, k) != pa.get_entry_swapped(b, k)] == [0, 4, 5]
    for m in KP_MODELS:
        ka, kb = pa.find_model(da, m.name), pa.find_model(db_, m.name)
        assert ka['blob_index'] == kb['blob_index'] and gl.blob(wa, ka['blob_index']) == gl.blob(wb, kb['blob_index'])


def test_rk_filter_signal_paths(built_rk):
    """The key takes the place of the tone filters' output at the detector's start and is nowhere else: the wet and dry
    paths are stock's. Self hears the tone filters, as stock. Stereo: a detector per side, the larger works both. And
    Rochester's 2 ms delays are stock's records, one per side."""
    import graph_lib as gl
    import patch_amp as pa
    _, w, b0, db = ef_parts(built_rk[0] / "rk5.l6ia")
    eq = lambda x: f"eq(eq({x}))"
    for m in RK_MODELS:
        blob = gl.blob(w, pa.find_model(db, m.name)['blob_index'])
        comp, st = blob[blob[2] + 1], m.folder
        stock = sc.walk(b0, m.comp)[0]
        assert len(stock) == 1 + st and stock[0].count("0x81c(eq(eq(eq(L))))") == 1 and stock[0].count("0x81c(") == 1 + st
        for key in ({"L": "kL", "R": "kR"}, "K", None):
            a, b = (key["L"], key["R"]) if isinstance(key, dict) else (key, key) if key else ("eq(eq(eq(L)))", "eq(eq(eq(R)))")
            if st:
                hear = eq(a) if a == b else f"mix({eq(a)},{eq(b)})"
                chain = {"L": eq(a), "R": eq(b)}
            else:
                hear = eq(f"mix({a},{b})" if isinstance(key, dict) else a)
                chain = {"L": hear}
            want = stock
            for s, x in chain.items():
                want = [y.replace(f"0x81c(eq(eq(eq({s}))))", f"0x81c({x})") for y in want]
            assert sc.walk(b0, comp, key, {m.ports}) == (want, hear), (m.name, key)
            assert sc.walk(b0, comp, key, set()) == (want, None)
        hs, hn = gl.header(b0, m.comp)[1], gl.header(b0, comp)[1]
        recs = [b0[h[5]: h[5] + 4 * h[4]] for h in (hs, hn)]
        assert hs[4] == hn[4] == m.delays == (1 + st if m in (sc.ROCHESTER, sc.ROCHESTER_ST) else 0)
        assert recs[0] == recs[1] == [x for k in range(m.delays) for x in (k + 1, 1, 0, 0x400)]
        assert not hn[4] or hn[5] != hs[5]


def test_rk_filter_knobs(built_rk):
    """Every stock knob and the meter reach the same members as in the stock block; the types Kinky Comp's blob swaps in are
    on the same members (LA Studio Comp's and Red Squeeze's too); Key writes both taps; the cuts their filters."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    _, w, b0, db = ef_parts(built_rk[0] / "rk5.l6ia")
    for m in RK_MODELS:
        got, meters, swaps, n = [], [], [], m.n_src + 1
        lay = sc.Layout(True, True, True, m, True)
        back = {j + 1: k + 1 for k, j in enumerate(lay.member_move)}   # new path -> the stock one
        for name in (m.src, m.name):
            blob = gl.blob(w, pa.find_model(db, name)['blob_index'])
            t, x = gl.table(b0, blob[blob[2] + 1]), mb.Blob.load(blob)
            assert not mb.stock_rules(x)
            old = (lambda p: p) if name == m.src else (lambda p: back.get(p, p))
            got.append([(tuple(ss), old(p[0]) if p[0] else 0, t[p[0] - 1][6] if p[0] else -1, pid, ops)
                        for p, pid, _, ops, ss in sc.writers_of(x)])
            meters.append([old(x.value(x.pm[nd[0] + 1])[0]) for nd in gl.map_tables(x.pm)[0] if nd[3] == sc.READ_OP])
            swaps.append({old(r[0]): (t[r[0] - 1][6], r[1]) for r in x.tree[1:] if r[1] != 0xffffffff})
        assert got[1][:len(got[0])] == got[0] and got[0], m.name
        assert meters[0] == meters[1] == m.meters
        assert swaps[0] == swaps[1] and {k: v[1] for k, v in swaps[0].items()} == m.swaps
        want = {sc.KINKY.title: [(0x102, 0x2711), (0x2719, 0x2710)], sc.STUDIO.title: [(0x23f3, 0x239e)],
                sc.SQUEEZE.title: [(0x102, 0x2711), (0x2719, 0x2710), (0x832, 0x225)]}.get(m.title, [])
        assert sorted(swaps[0].values()) == sorted(want * (1 + m.folder))
        assert sorted((s[0], t, pid) for s, _, t, pid, _ in got[1][len(got[0]):]) == [(n, it.TAP_ID, 1), (n, it.TAIL_ID, 1)] + \
            [(n + 1, sc.BIQUAD, 2)] * (1 + m.folder) + [(n + 2, sc.BIQUAD, 2)] * (1 + m.folder) + [(n + 3, -1, m.ports)], m.name
        names = [p['name'] for p in pa.find_model(db, m.name)['params']]
        assert names[m.n_src:] == ["Key", "KeyLowCut", "KeyHighCut", "KeyListen"] and len(set(names)) == len(names)


# ---------------------------------------------------------------- NAM_KEY_3BAND, NAM_3BAND_FIX (docs/TBC_TEST1.md)
B3_ENV = {**RK_ENV, "NAM_KEY_CUT_OFF": "1", "NAM_KEY_3BAND": "1", "NAM_3BAND_FIX": "1"}
B3_MODELS = [sc.BAND3, sc.BAND3_ST]


@pytest.fixture(scope="module")
def built_b3(built_kp):
    d = built_kp[0]
    log_fix = run(FLOOR / "stage_3band_fix.py", d / "s2.l6ia", d / "b2.l6ia", env=B3_ENV)
    run(FLOOR / "stage_sidechain.py", d / "b2.l6ia", d / "b3.l6ia", env=B3_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "b3.l6ia", d / "b4.l6ia", env=B3_ENV)
    run(FLOOR / "stage_sidechain.py", "--graphs", d / "b4.l6ia", d / "b5.l6ia", env=B3_ENV)
    return d, log_fix, log_main


def test_3band_filter_models():
    """Preset ids are fixed: presets name them. The stereo block has a Detector knob more: its slots are one further on."""
    lays = [sc.Layout(True, True, True, m, True, True) for m in B3_MODELS]
    assert [(m.pid, m.src_pid, m.display) for m in B3_MODELS] == [(426, 367, "3-Band Comp Key"), (427, 368, "3-Band Comp Key Stereo")]
    assert [x.cost for x in lays] == [765, 1440]
    assert [(x.key_slot, x.listen_slot, x.n_par, x.port, x.cut_ports) for x in lays] == [(13, 16, 16, 0, [1, 2]), (14, 17, 17, 1, [2, 3])]
    out = run("-c", f"import sys; sys.path.insert(0, {str(FLOOR)!r}); import listen_table_arm as lt; print(lt.MODELS)", env=B3_ENV)
    assert [x for x in eval(out) if "3Band" in x[0]] == [(m.name, m.pid, x.listen_slot - 1) for m, x in zip(B3_MODELS, lays)]


def test_3band_filter_build(built_b3):
    """All twenty-six blocks are in their folders. The fix is one word of the stock stereo model's blob; every other stock blob is
    stock's; and the checks of the finished image pass."""
    import graph_lib as gl
    import patch_amp as pa
    import stage_3band_fix as fx
    d, log_fix, log = built_b3
    assert "writer 34 goes to path 28" in log_fix
    assert "preset id 426, DSP cost 765" in log and "preset id 427, DSP cost 1440" in log
    assert "subcategory 3 of category 3, 20 items" in log and "subcategory 3 of category 9, 6 items" in log
    assert "preset id 427" in run(FLOOR / "stage_sidechain.py", "--check", d / "b5.l6ia", env=B3_ENV)
    assert "all eight" in run(FLOOR / "stage_3band_fix.py", "--check", d / "b5.l6ia", env=B3_ENV)
    _, wa, _, _ = ef_parts(d / "s2.l6ia")
    _, wb, _, db = ef_parts(d / "b5.l6ia")
    k = pa.find_model(db, fx.MODEL)["blob_index"]
    differ = [j for j in range(1, 862) if gl.blob(wa, j) != gl.blob(wb, j)]
    assert k in differ and sum(a != b for a, b in zip(gl.blob(wa, k), gl.blob(wb, k))) == 1
    # (Key Listen Output's knob is on HD2_AppDSP1's blob; the 3-band blob is the only effect's that differs)
    assert [n["name"] for n in db["models"] if n["blob_index"] in differ and "App" not in n["name"]] == [fx.MODEL]


def test_3band_filter_paths(stock):
    """Each band's detector hears its own band of the key, through the same filters as that band of the sound; the sound's
    own path is stock's, and so is everything with Key = Self. Key Listen hears the key before it is split."""
    import graph_lib as gl
    _, w, b0, _ = ef_parts(stock)
    for m, off in ((m, off) for m in B3_MODELS for off in (False, True)):
        lay, st = sc.Layout(True, True, True, m, True, off), m.folder
        nb, (comp,) = sc.add_composites(b0, [lay])
        for own in (set(), set(range(m.ports))):       # (stereo: the Detector knob's port)
            before = sc.walk(b0, m.comp, None, own)[0]
            assert len(before) == 1 + st and sum(s.count("abs(") for s in before) == (3 if not st else 12 if own else 6)
            cuts = "eq(eq({}))" if not off else "{}"
            for key in ({"L": "kL", "R": "kR"}, "K"):
                a, b = (key["L"], key["R"]) if isinstance(key, dict) else (key, key)
                chain = {"L": cuts.format(a), "R": cuts.format(b)} if st else {"L": cuts.format(f"mix({a},{b})" if a != b else a)}
                want = before
                for side, x in chain.items():
                    for n in (2, 4):                   # (high and low: two filters, mid: four)
                        want = [s.replace("abs(" + "eq(" * n + f"level({side})" + ")" * n + ")", "abs(" + "eq(" * n + x + ")" * n + ")")
                                for s in want]
                got, heard = sc.walk(nb, comp, key, own | {m.ports})
                assert got == want and "level(" in got[0] and not any(f"abs(eq(eq(level({s}" in g for g in got for s in "LR")
                hear = list(chain.values())
                assert heard == (hear[0] if len(set(hear)) == 1 else f"mix({','.join(hear)})"), (m.name, off, key)
            if off:
                assert sc.walk(nb, comp, None, own)[0] == before


def test_3band_filter_knobs(stock):
    """The key's own crossover filters have the settings and the knobs of the stock filters they copy, with Line 6's fault as
    with the fix; the stock knobs and the three meters stay on their members."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    import stage_3band_fix as fx
    _, w, b0, db = ef_parts(stock)
    fixed = fx.fix(gl.blob(w, pa.find_model(db, fx.MODEL)["blob_index"]))[0]
    with pytest.raises(AssertionError):
        fx.check_blob(gl.blob(w, pa.find_model(db, fx.MODEL)["blob_index"]))
    with pytest.raises(AssertionError):
        fx.fix(fixed)                                  # (only once, and only stock's)
    for m, words in ((sc.BAND3, None), (sc.BAND3_ST, None), (sc.BAND3_ST, fixed)):
        old = words or gl.blob(w, pa.find_model(db, m.src)["blob_index"])
        lay = sc.Layout(True, True, True, m, True, True)
        nb, (comp,) = sc.add_composites(b0, [lay])
        kb = sc.key_blob(old, comp, lay)
        sc.verify_key_blob(old, kb, nb, comp, lay)
        x, y = mb.Blob.load(old), mb.Blob.load(kb)
        of = lambda b, p: sorted((pid, kd, tuple(sl)) for q, pid, kd, _, sl in sc.writers_of(b) if q == [p])
        pin = lambda b, p: sorted((r[1], tuple(b.value(r[2])), r[3]) for r in b.pins if b.value(r[0]) == [p])
        assert len(lay.twins) == (16 if m.folder else 8) == len({k for _, k in lay.twins})
        for p, k in lay.twins:
            assert of(y, p) == of(y, lay.slot_move.get(k + 1, k + 1)) == of(x, k + 1) and pin(y, p) == pin(x, k + 1) and len(pin(y, p)) == 4
            assert sc.gl.table(b0, m.comp)[k][6] == sc.BIQUAD
        every = [sl for p, k in lay.twins for _, _, sl in of(y, p)]
        assert (every.count((4,)), every.count((5,))) == ((4, 4) if not m.folder else (8, 8))      # Lo X Freq, Hi X Freq
        alone = [k for p, k in lay.twins if not of(y, p)]
        assert alone == ([27] if m.folder and not words else [])                # Line 6's fault, and with the fix none
        rd = [y.value(y.pm[nd[0] + 1])[0] for nd in gl.map_tables(y.pm)[0] if nd[3] == sc.READ_OP]
        assert rd == [lay.slot_move.get(p, p) for p in m.meters] and len(rd) == 3


# ---------------------------------------------------------------- NAM_HDRIVE_FIX (docs/HDF_TEST1.md)
def test_hdrive_fix(stock, tmp_path):
    """The stock stereo Horizon Drive with one link more in its knob map: Gate Range on the left side's gate too, as on the right one and as
    in the mono block. Every other blob and Entry is stock's, and the stage takes stock's block only."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    import stage_hdrive_fix as hf
    data, _ = pa.load_l6ia_from_any(str(stock))
    db, w = hf.parts(data)
    k = pa.find_model(db, hf.MODEL)["blob_index"]
    old = gl.blob(w, k)
    with pytest.raises(AssertionError, match="path 60"):
        hf.check_blob(old)
    new, node = hf.fix(old)
    with pytest.raises(AssertionError):
        hf.fix(new)                                    # (only once)
    a, b = knobs_of(mb.Blob.load(old)), knobs_of(mb.Blob.load(new))
    left, right = [next(q for q in a if q[:2] == (p, hf.GAIN)) for p in (60, 30)]
    assert (a[left][0], a[right][0]) == ([], [hf.SLOT]) and b[left] == b[right] == a[right] and len(new) == len(old) + 4
    assert {q: v for q, v in a.items() if q != left} == {q: v for q, v in b.items() if q != left}
    # (the same curves on both sides, and the same settings but for the shelf's Q, which this type of filter has no use for)
    x = mb.Blob.load(new)
    pin = lambda p: {r[1]: tuple(x.value(r[2])) for r in x.pins if x.value(r[0]) == [p] and r[1] != 4}
    assert pin(30) == pin(60) == {1: (6,), 2: (sc.F(35.0),), 3: (sc.F(-30.0),)}
    a, b = tmp_path / "a.l6ia", tmp_path / "b.l6ia"
    a.write_bytes(data)
    assert "node 74 too" in run(FLOOR / "stage_hdrive_fix.py", a, b)
    assert "both sides" in run(FLOOR / "stage_hdrive_fix.py", "--check", b)
    img, _ = pa.load_l6ia_from_any(str(b))
    wb = gl.e2_words(pa.get_entry_swapped(img, 5))
    assert [j for j in range(len(gl.directory(w))) if gl.blob(w, j) != gl.blob(wb, j)] == [k] and gl.blob(wb, k) == new
    assert all(pa.get_entry_swapped(img, j) == pa.get_entry_swapped(data, j) for j in range(8) if j != 5)


def test_hdrive_fix_keeps_blob0_for_nam_full(tmp_path):
    """NAM Full's engine reads its table in Blob 0 from a fixed place on the eMMC: with NAM_FULL=1 the longer blob is paid for with four words
    of the dead stock directory, so the rebuilt directory, Blob 0 and all after them stay, and every blob reads the same."""
    import graph_lib as gl
    import stage_hdrive_fix as hf
    blobs = [[9] * 5, [1] * 30, [2] * 20, [3] * 10]     # (Blob 0, then the others in front of it)
    head, dead, off, at = 6, 2 * len(blobs), {}, 6 + 2 * len(blobs)
    for k in (1, 2, 3):
        off[k] = at
        at += len(blobs[k])
    off[0] = at + 2 * len(blobs)
    w = [0x28267E5E, 4, len(blobs), at, off[0], off[0] + 5] + [7] * dead + sum(blobs[1:], []) + \
        [x for k in range(4) for x in (len(blobs[k]), off[k])] + blobs[0]
    assert head + dead == off[1] and [gl.blob(w, k) for k in range(4)] == blobs
    new = gl.replace_blob(w, 2, [5] * 24)
    out = hf.keep_blob0(w, new)
    assert out[3:6] == w[3:6] and len(out) == len(w) and gl.directory(out)[0] == gl.directory(w)[0]
    assert [gl.blob(out, k) for k in range(4)] == [blobs[0], blobs[1], [5] * 24, blobs[3]]
    with pytest.raises(AssertionError, match="no room"):
        hf.keep_blob0(w, gl.replace_blob(w, 2, [5] * 40))


# ---------------------------------------------------------------- NAM_KEY_OPTO, _TRANSIENT, _DELAY (docs/ODT_TEST1.md)
OD_ENV = {**B3_ENV, "NAM_KEY_OPTO": "1", "NAM_KEY_TRANSIENT": "1", "NAM_KEY_DELAY": "1"}
OD_MODELS = [sc.OPTO, sc.OPTO_ST, sc.TRANSIENT, sc.TRANSIENT_ST, sc.DUCKED, sc.DUCKED_ST]


@pytest.fixture(scope="module")
def built_od(built_b3):
    d = built_b3[0]
    run(FLOOR / "stage_sidechain.py", d / "b2.l6ia", d / "o3.l6ia", env=OD_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "o3.l6ia", d / "o4.l6ia", env=OD_ENV)
    run(FLOOR / "stage_sidechain.py", "--graphs", d / "o4.l6ia", d / "o5.l6ia", env=OD_ENV)
    return d, log_main


def test_od_filter_models():
    """Preset ids are fixed: presets name them. Ducked Delay's two hidden knobs, tempo sync, move past the Key's."""
    lays = [sc.Layout(True, True, True, m, True, True) for m in OD_MODELS]
    assert [(m.pid, m.src_pid, m.display) for m in OD_MODELS] == [
        (428, 651, "Ampeg Opto Comp Key"), (429, 652, "Ampeg Opto Comp Key St"),
        (586, 586, "Transient Shaper Key"), (587, 587, "Transient Shaper Key St"),
        (431, 77, "Ducked Delay Key"), (434, 85, "Ducked Delay Key Stereo")]
    assert [x.cost for x in lays] == [755, 1170, 2295, 4150, 431, 648]
    assert [(x.key_slot, x.listen_slot, x.listen_index, x.n_par, x.port, x.cut_ports) for x in lays] == [
        (5, 8, 7, 8, 0, [1, 2])] * 2 + [(7, 10, 9, 10, 0, [1, 2])] * 2 + [(13, 16, 14, 17, 3, [4, 5]), (13, 16, 15, 18, 3, [4, 5])]
    assert [x.knob_move for x in lays] == [{}] * 4 + [{13: 17, 14: 18}] * 2
    assert sc.slots_of(lays[4]) == [1, 2, 3, 4, 5, 6, *range(8, 19)] and sc.slots_of(lays[5]) == list(range(1, 19))
    out = run("-c", f"import sys; sys.path.insert(0, {str(FLOOR)!r}); import listen_table_arm as lt; print(lt.MODELS)", env=OD_ENV)
    assert eval(out)[-6:] == [(m.name, m.pid, x.listen_index) for m, x in zip(OD_MODELS, lays)]


def test_od_filter_build(built_od):
    """All thirty-two blocks are in their folders, the delay's in Delay; every stock model is stock's but those whose number went;
    and the checks of the finished image pass. With real-gear names the short names fit."""
    import csv
    import graph_lib as gl
    import patch_amp as pa
    import stage_main as sm
    d, log = built_od
    for pid, cost in ((428, 755), (429, 1170), (586, 2295), (587, 4150), (431, 431), (434, 648)):
        assert f"preset id {pid}, DSP cost {cost}" in log
    assert "subcategory 3 of category 3, 24 items" in log and "subcategory 3 of category 6, 2 items" in log
    assert "preset id 434" in run(FLOOR / "stage_sidechain.py", "--check", d / "o5.l6ia", env=OD_ENV)
    _, wa, _, _ = ef_parts(d / "b5.l6ia")
    data, wb, _, db = ef_parts(d / "o5.l6ia")
    im = sm.Image(pa.get_entry_swapped(data, 0))
    assert [j for j in range(1, 863) if gl.blob(wa, j) != gl.blob(wb, j)] == []
    tab1, tab2 = im.u32(sm.TAB1_BASE_PTRS[0]), im.u32(sm.TAB2_BASE_PTR)
    n1, n2 = (pa._decode_thumb_movw(im.rd(x, 4))[1] for x in (sm.TAB1_CNT_INSN, sm.TAB2_CNT_INSN))
    ni = {m["name"]: m["words"][2] for m in db["models"]}
    ids = {struct.unpack("<IH", im.rd(tab1 + 12 * i, 6)) for i in range(n1)}
    t2 = {im.u32(tab2 + 44 * i): im.rd(tab2 + 44 * i, 44) for i in range(n2)}
    for m in OD_MODELS:
        assert (ni[m.name], m.pid) in ids and [p for n, p in ids if n == ni[m.src]] == ([m.src_pid] if m.listed else [])
        a, b = t2[ni[m.src]], t2[ni[m.name]]
        assert a[20:24] == b[20:24] and a[36:] == b[36:], m.name          # (the category, stereo, "is a delay")
        n = m.n_src - m.hidden
        assert struct.unpack_from("<3I", a, 24) == (n, m.n_src, m.n_src)
        assert struct.unpack_from("<3I", b, 24) == (n + 4, m.n_src + 4, m.n_src + 4)
    names = {r["internal"]: r["real_name"] for r in csv.DictReader(open(FLOOR.parent / "names" / "real_names.csv", encoding="utf-8"))}
    got = {}
    for m in OD_MODELS:
        real = names.get(m.src)

        class Menu:                                    # a menu with the one renamed item
            u32 = staticmethod(lambda va: 1)
            rd = staticmethod(lambda va, n: struct.pack("<IIiH", 1, 0, -1, m.src_pid) + (real or m.title[:-4]).encode().ljust(34, b"\0"))
        got[m.name] = sc.names_in(Menu, sm, m)
    assert [got[m.name][1] for m in OD_MODELS] == ["Ampeg Opto Key", "AmpegOpto Key St", "Transient Key", "Transient Key St",
                                                  "TC 2290 Key", "TC 2290 Key St"]


def test_od_filter_paths(stock):
    """Only what turns the sound down (or, for the Transient Shaper, up and down) hears the key; the sound's own path is stock's,
    and so is everything with Key = Self, with the delay's cuts and its Dyn Type on or off. Key Listen hears the key alone."""
    from itertools import combinations
    _, _, b0, _ = ef_parts(stock)
    det = {sc.OPTO.title: "abs(eq(eq(0x81c(level({})))))", sc.TRANSIENT.title: "0x40d({})", sc.DUCKED.title: "0x440(level({}))"}
    for m, off in ((m, off) for m in OD_MODELS for off in (False, True)):
        lay, st, form = sc.Layout(True, True, True, m, True, off), m.folder, det[m.title]
        nb, (comp,) = sc.add_composites(b0, [lay])
        cuts = "eq(eq({}))" if not off else "{}"
        for own in (set(c) for k in range(m.ports + 1) for c in combinations(range(m.ports), k)):
            before = sc.walk(b0, m.comp, None, own)[0]
            for key in ({"L": "kL", "R": "kR"}, "K"):
                a, b = (key["L"], key["R"]) if isinstance(key, dict) else (key, key)
                chain = {"L": cuts.format(a), "R": cuts.format(b)} if st else {"L": cuts.format(f"mix({a},{b})" if a != b else a)}
                want, seen = before, 0
                for side, x in chain.items():
                    seen += sum(s.count(form.format(side)) for s in want)
                    want = [s.replace(form.format(side), form.format(x)) for s in want]
                assert seen == (1 + st) * (4 if m.title == sc.TRANSIENT.title else 1), (m.name, own, before)
                got, heard = sc.walk(nb, comp, key, own | {m.ports})
                assert got == want, (m.name, own, key)
                hear = list(chain.values())
                assert heard == (hear[0] if len(set(hear)) == 1 else f"mix({','.join(hear)})")
            if off:
                assert sc.walk(nb, comp, None, own)[0] == before


def knobs_of(x):
    """{(path, pid, kind): (the slots upstream of it through any nodes, the nodes' ops)} of a model blob's writers."""
    import graph_lib as gl
    nodes, edges = gl.map_tables(x.pm)
    slot = {r[0]: r[2] for r in (x.pm[x.pm[6] + 4 * k: x.pm[6] + 4 * k + 4] for k in range(x.pm[21]))}
    out = {}
    for k, n in enumerate(nodes):
        if n[3] == sc.WRITE_OP:
            seen, todo = set(), [k]
            while todo:
                a = todo.pop()
                if a not in seen:
                    seen.add(a)
                    todo += [f for f, t, _, _ in edges if t == a]
            out[x.value(x.pm[n[0]])[0], x.pm[n[0] + 1], x.pm[n[0] + 2]] = (
                sorted(slot[a] for a in seen if a in slot), sorted(nodes[a][3] for a in seen))
    return out


def test_od_filter_knobs(stock):
    """Ampeg Opto Comp: Compression sets the key's own gain as it sets the sound's. Ducked Delay: tempo sync works on the same
    members from its new slots, and Time and the note value name each other's new slots. The others keep their knobs."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    import stage_main as sm
    data, _ = pa.load_l6ia_from_any(stock)
    e4 = pa.get_entry_swapped(data, 4)
    _, w, b0, db = ef_parts(stock)
    for m in OD_MODELS:
        old = gl.blob(w, pa.find_model(db, m.src)["blob_index"])
        lay = sc.Layout(True, True, True, m, True, True)
        nb, (comp,) = sc.add_composites(b0, [lay])
        kb = sc.key_blob(old, comp, lay)
        sc.verify_key_blob(old, kb, nb, comp, lay)
        x, y = mb.Blob.load(old), mb.Blob.load(kb)
        assert not mb.stock_rules(y)
        ours = {p for ps in lay.filter_paths for p in ps} | set(lay.tap_paths) | {p for p, _ in lay.twins}
        a, b = knobs_of(x), knobs_of(y)
        move = lambda sl: sorted(lay.knob_move.get(k, k) for k in sl)
        want = {(lay.slot_move.get(q, q) if q else 0, pid, kd): (move(sl), ops) for (q, pid, kd), (sl, ops) in a.items()}
        for slot, q in m.links:                        # Transient Shaper Stereo: Attack and Sustain on the right side too
            was = want[lay.slot_move[q], 1, 1]
            assert was[0] == []
            want[lay.slot_move[q], 1, 1] = ([slot], sorted(was[1] + [sc.FLOAT_INPUT_OP]))
        assert m.links == (((1, 17), (2, 16)) if m is sc.TRANSIENT_ST else ())
        assert {k: v for k, v in b.items() if k[0] not in ours and not (k[0] == 0 and k[1] >= m.ports)} == want, m.name
        assert len(lay.twins) == (1 + m.folder if m.title == sc.OPTO.title else 0)
        for p, k in lay.twins:                         # Compression, slot 1, through the same curve
            assert {key[1:]: v for key, v in b.items() if key[0] == p} == {key[1:]: v for key, v in a.items() if key[0] == k + 1}
            assert [v[0] for key, v in b.items() if key[0] == p] == [[1]]
        new4 = sc.apply_e4(e4, 900, lay)[0]
        mod = sc.verify_e4(e4, new4, 900, lay)
        ps = {p["name"]: p for p in mod["params"]}
        assert [p["name"] for p in mod["params"]][lay.listen_index] == "KeyListen"
        if m.title == sc.DUCKED.title:
            assert (ps["TempoSync1"]["slot"], ps["SyncSelect1"]["slot"]) == (17, 18)
            assert [ps["Time"]["meta"][k] for k in ("coupledIndex", "toggleSelectIndex")] == ["18", "17"]
            assert [ps["SyncSelect1"]["meta"][k] for k in ("coupledIndex", "toggleSelectIndex")] == ["1", "17"]
            assert [ps[k]["meta"]["displayName"] for k in ("LowCut", "KeyLowCut", "HighCut", "KeyHighCut")] == [
                "Low Cut", "Key Low Cut", "High Cut", "Key High Cut"]
            assert mod["params"][-1] is ps["SyncSelect1"]
            # the Floor finds the two by name (0x28124218: the knob's entry "sync" = "1" -> their string numbers), wherever they are
            im = sm.Image(pa.get_entry_swapped(data, 0))
            S = db["strings"]
            assert [S.index(k) for k in ("sync", "1", "TempoSync1", "SyncSelect1")] == [0x84, 0x85, 0xc3, 0xa0]
            assert [im.rd(va, 2).hex() for va in (0x28124236, 0x2812425c, 0x28124278, 0x2812427e)] == ["8422", "852b", "c323", "a023"]
            assert ps["Time"]["meta"]["sync"] == "1"


# ---------------------------------------------------------------- NAM_KEY_FLANGER (docs/DFK_TEST1.md)
DF_ENV = {**OD_ENV, "NAM_KEY_FLANGER": "1"}
DF_MODELS = [sc.FLANGER, sc.FLANGER_ST]


@pytest.fixture(scope="module")
def built_df(built_b3):
    d = built_b3[0]
    run(FLOOR / "stage_sidechain.py", d / "b2.l6ia", d / "f3.l6ia", env=DF_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "f3.l6ia", d / "f4.l6ia", env=DF_ENV)
    run(FLOOR / "stage_sidechain.py", "--graphs", d / "f4.l6ia", d / "f5.l6ia", env=DF_ENV)
    return d, log_main


def test_flanger_models():
    """Preset ids are fixed: presets name them. The two hidden knobs, tempo sync, move past the Key's."""
    lays = [sc.Layout(True, True, True, m, True, True) for m in DF_MODELS]
    assert [(m.pid, m.src_pid, m.display) for m in DF_MODELS] == [
        (453, 304, "Dynamix Flanger Key"), (454, 305, "Dynamix Flanger Key St")]
    assert [x.cost for x in lays] == [535, 730]
    assert [(x.key_slot, x.listen_slot, x.listen_index, x.n_par, x.port, x.cut_ports) for x in lays] == [(14, 17, 16, 19, 0, [1, 2])] * 2
    assert [x.knob_move for x in lays] == [{14: 18, 15: 19}] * 2 and sc.slots_of(lays[0]) == list(range(1, 20))
    out = run("-c", f"import sys; sys.path.insert(0, {str(FLOOR)!r}); import listen_table_arm as lt; print(lt.MODELS)", env=DF_ENV)
    assert eval(out)[-2:] == [(m.name, m.pid, 16) for m in DF_MODELS]


def test_flanger_build(built_df):
    """Both blocks are in the new folder of Modulation, the other folders as before; the rows are the stock block's; and the checks
    of the finished image pass."""
    import graph_lib as gl
    import patch_amp as pa
    import stage_main as sm
    d, log = built_df
    assert "preset id 453, DSP cost 535" in log and "preset id 454, DSP cost 730" in log
    for cat, n in ((3, 24), (6, 2), (5, 2)):
        assert f"subcategory 3 of category {cat}, {n} items" in log
    assert "preset id 454" in run(FLOOR / "stage_sidechain.py", "--check", d / "f5.l6ia", env=DF_ENV)
    _, wa, _, _ = ef_parts(d / "b5.l6ia")
    data, wb, _, db = ef_parts(d / "f5.l6ia")
    im = sm.Image(pa.get_entry_swapped(data, 0))
    assert [j for j in range(1, 863) if gl.blob(wa, j) != gl.blob(wb, j)] == []
    tab2 = im.u32(sm.TAB2_BASE_PTR)
    n2 = pa._decode_thumb_movw(im.rd(sm.TAB2_CNT_INSN, 4))[1]
    t2 = {im.u32(tab2 + 44 * i): im.rd(tab2 + 44 * i, 44) for i in range(n2)}
    ni = {m["name"]: m["words"][2] for m in db["models"]}
    for m in DF_MODELS:
        a, b = t2[ni[m.src]], t2[ni[m.name]]
        assert a[20:24] == b[20:24] and a[36:] == b[36:] and a[21] == 7, m.name          # (Modulation, stereo)
        assert struct.unpack_from("<3I", a, 24) == (13, 15, 15) and struct.unpack_from("<3I", b, 24) == (17, 19, 19)


def test_flanger_paths(stock):
    """Only the envelope hears the key: the sound, the LFO and the Manual knob are stock's, and with Key = Self everything is. The
    envelope's gate (Ctl Select) comes after it. Stereo: the larger side of the key, one control signal for both sides."""
    _, _, b0, _ = ef_parts(stock)
    for m, off in ((m, off) for m in DF_MODELS for off in (False, True)):
        lay, st = sc.Layout(True, True, True, m, True, off), m.folder
        sc.check_stock_gate(b0, m)
        nb, (comp,) = sc.add_composites(b0, [lay])
        cuts = "eq(eq({}))" if not off else "{}"
        before = sc.walk(b0, m.comp, None, set())[0]
        env = "0x225(0x40d(0x81c(0x216(eq({}),0x2714()))))"
        assert [s.count(env.format("max(L,R)" if st else "L")) for s in before] == [1] * (1 + st)
        for key in ({"L": "kL", "R": "kR"}, "K"):
            a, b = (key["L"], key["R"]) if isinstance(key, dict) else (key, key)
            one = [cuts.format(a), cuts.format(b)] if st else [cuts.format(f"mix({a},{b})" if a != b else a)]
            want = [s.replace(env.format("max(L,R)" if st else "L"), env.format(f"max({one[0]},{one[1]})" if st else one[0])) for s in before]
            got, heard = sc.walk(nb, comp, key, {m.ports})
            assert got == want and got != before, (m.name, key)
            assert heard == (one[0] if len(set(one)) == 1 else f"mix({','.join(one)})")
        if off:
            assert sc.walk(nb, comp, None, set())[0] == before


def test_flanger_knobs(stock):
    """Every stock knob works on the same members as in stock, tempo sync from its new slots; the Floor finds that by name."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(stock)
    e4 = pa.get_entry_swapped(data, 4)
    _, w, b0, db = ef_parts(stock)
    for m in DF_MODELS:
        old = gl.blob(w, pa.find_model(db, m.src)["blob_index"])
        lay = sc.Layout(True, True, True, m, True, True)
        nb, (comp,) = sc.add_composites(b0, [lay])
        kb = sc.key_blob(old, comp, lay)
        sc.verify_key_blob(old, kb, nb, comp, lay)
        x, y = mb.Blob.load(old), mb.Blob.load(kb)
        assert not mb.stock_rules(y)
        ours = {p for ps in lay.filter_paths for p in ps} | set(lay.tap_paths)
        a, b = knobs_of(x), knobs_of(y)
        want = {(lay.slot_move.get(q, q) if q else 0, pid, kd): (sorted(lay.knob_move.get(k, k) for k in sl), ops)
                for (q, pid, kd), (sl, ops) in a.items()}
        assert {k: v for k, v in b.items() if k[0] not in ours and k[0] != 0} == want, m.name
        assert [v[0] for v in a.values() if 14 in v[0]] == [[1, 14, 15]]                         # Speed and tempo sync: the LFO
        assert [v[0] for v in b.values() if 18 in v[0]] == [[1, 18, 19]]
        new4 = sc.apply_e4(e4, 900, lay)[0]
        mod, src = sc.verify_e4(e4, new4, 900, lay), pa.find_model(db, m.src)
        ps = {p["name"]: p for p in mod["params"]}
        names = [p["name"] for p in mod["params"]]
        assert names[lay.listen_index] == "KeyListen" and names[-2:] == ["SyncSelect1", "TempoSync1"]
        assert (ps["SyncSelect1"]["slot"], ps["TempoSync1"]["slot"]) == (18, 19) and ps["Speed"]["meta"]["sync"] == "1"
        assert (src["meta"]["displayParamCount"], mod["meta"]["displayParamCount"]) == ("13", "17")
        assert [p["name"] for p in src["params"]] == [n for n in names if not n.startswith("Key")]
        for p in src["params"]:
            q = ps[p["name"]]
            assert [q[k] for k in ("type", "min", "max", "default")] == [p[k] for k in ("type", "min", "max", "default")]


# ---------------------------------------------------------------- NAM_KEY_SWELL_DELAY, NAM_DB_PACK (docs/SDK_TEST1.md)
SD_ENV = {**DF_ENV, "NAM_KEY_SWELL_DELAY": "1", "NAM_DB_PACK": "1"}
SD_MODELS = [sc.ADRIATIC, sc.ADRIATIC_ST, sc.VINTAGE, sc.VINTAGE_ST]


@pytest.fixture(scope="module")
def built_sd(built_b3):
    d = built_b3[0]
    log_sc = run(FLOOR / "stage_sidechain.py", d / "b2.l6ia", d / "d3.l6ia", env=SD_ENV)
    log_main = run(FLOOR / "stage_main.py", d / "d3.l6ia", d / "d4.l6ia", env=SD_ENV)
    run(FLOOR / "stage_sidechain.py", "--graphs", d / "d4.l6ia", d / "d5.l6ia", env=SD_ENV)
    return d, log_sc, log_main


def test_swell_delay_models():
    """Preset ids are fixed: presets name them. The two hidden knobs, tempo sync, stay on slots 25 and 26."""
    lays = [sc.Layout(True, True, True, m, True, True) for m in SD_MODELS]
    assert [(m.pid, m.src_pid, m.display) for m in SD_MODELS] == [
        (455, 345, "Adriatic Swell Key"), (456, 346, "Adriatic Swell Key Stereo"), (457, 347, "Vintage Swell Key"), (458, 348, "Vintage Swell Key Stereo")]
    assert [x.cost for x in lays] == [785, 1320, 550, 930]
    assert [(x.key_slot, x.listen_slot, x.listen_index, x.n_par, x.port, x.cut_ports) for x in lays] == [
        (12, 15, 14, 17, 0, [1, 2]), (14, 17, 16, 19, 0, [1, 2]), (12, 15, 14, 17, 3, [4, 5]), (15, 18, 15, 18, 1, [2, 3])]
    assert [x.knob_move for x in lays] == [{25: 25, 26: 26}] * 4 and sc.slots_of(lays[3]) == [*range(1, 11), *range(13, 19), 25, 26]
    out = run("-c", f"import sys; sys.path.insert(0, {str(FLOOR)!r}); import listen_table_arm as lt; print(lt.MODELS)", env=SD_ENV)
    assert eval(out)[-4:] == [(m.name, m.pid, x.listen_index) for m, x in zip(SD_MODELS, lays)]


def test_swell_delay_build(built_sd):
    """All four are in Delay's Sidechain folder, after Ducked Delay; the rows are the stock blocks'; the checks of the finished image pass;
    every stock blob and every model's knobs are as they were."""
    import graph_lib as gl
    import patch_amp as pa
    import stage_main as sm
    d, log_sc, log = built_sd
    for pid, cost in ((455, 785), (456, 1320), (457, 550), (458, 930)):
        assert f"preset id {pid}, DSP cost {cost}" in log
    for cat, n in ((3, 24), (6, 6), (5, 2)):
        assert f"subcategory 3 of category {cat}, {n} items" in log
    assert "preset id 458" in run(FLOOR / "stage_sidechain.py", "--check", d / "d5.l6ia", env=SD_ENV)
    _, wa, _, da = ef_parts(d / "b5.l6ia")
    data, wb, _, db = ef_parts(d / "d5.l6ia")
    im = sm.Image(pa.get_entry_swapped(data, 0))
    assert [j for j in range(1, 863) if gl.blob(wa, j) != gl.blob(wb, j)] == []
    noff = lambda m: repr((m["name"], m["meta"], [{x: q[x] for x in q if x != "off"} for q in m["params"]]))
    was = {m["name"]: noff(m) for m in da["models"]}
    assert all(noff(m) == was[m["name"]] for m in db["models"] if m["name"] in was) and set(was) <= {m["name"] for m in db["models"]}
    tab2 = im.u32(sm.TAB2_BASE_PTR)
    n2 = pa._decode_thumb_movw(im.rd(sm.TAB2_CNT_INSN, 4))[1]
    t2 = {im.u32(tab2 + 44 * i): im.rd(tab2 + 44 * i, 44) for i in range(n2)}
    ni = {m["name"]: m["words"][2] for m in db["models"]}
    for m, n in zip(SD_MODELS, (11, 13, 11, 12)):
        a, b = t2[ni[m.src]], t2[ni[m.name]]
        assert a[20:24] == b[20:24] and a[36:] == b[36:], m.name
        assert struct.unpack_from("<3I", a, 24) == (n, n + 2, n + 2) and struct.unpack_from("<3I", b, 24) == (n + 4, n + 6, n + 6)


def test_swell_delay_paths(stock):
    """Only the swell hears the key: the sound that goes into the delay, the repeats and the delay lines are stock's, and with Key = Self
    everything is. Stereo: both sides of the key work one swell, which moves both sides, as in stock."""
    _, _, b0, _ = ef_parts(stock)
    for m, off in ((m, off) for m in SD_MODELS for off in (False, True)):
        lay, st = sc.Layout(True, True, True, m, True, off), m.folder
        sc.check_stock_gate(b0, m)
        nb, (comp,) = sc.add_composites(b0, [lay])
        cuts = "eq(eq({}))" if not off else "{}"
        for own in (set(), set(range(m.ports))):                   # (Vintage's own ports: Bit Depth)
            before = sc.walk(b0, m.comp, None, own)[0]
            swell = "0x2717(eq({}))"
            assert all(s.count(swell.format("mix(L,R)" if st else "L")) for s in before[:1 + st]), m.name
            for key in ({"L": "kL", "R": "kR"}, "K"):
                a, b = (key["L"], key["R"]) if isinstance(key, dict) else (key, key)
                one = [cuts.format(a), cuts.format(b)] if st else [cuts.format(f"mix({a},{b})" if a != b else a)]
                hears = one[0] if len(set(one)) == 1 else f"mix({one[0]},{one[1]})"
                want = [s.replace(swell.format("mix(L,R)" if st else "L"), swell.format(hears)) for s in before]
                got, heard = sc.walk(nb, comp, key, own | {m.ports})
                assert got == want and got != before and heard == hears, (m.name, key)
            if off:
                assert sc.walk(nb, comp, None, own)[0] == before


def test_swell_delay_knobs(stock):
    """Every stock knob works on the same members as in stock, with tempo sync; the Floor finds that by name."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(stock)
    e4 = pa.get_entry_swapped(data, 4)
    _, w, b0, db = ef_parts(stock)
    for m, shown in zip(SD_MODELS, (11, 13, 11, 12)):
        old = gl.blob(w, pa.find_model(db, m.src)["blob_index"])
        lay = sc.Layout(True, True, True, m, True, True)
        nb, (comp,) = sc.add_composites(b0, [lay])
        kb = sc.key_blob(old, comp, lay)
        sc.verify_key_blob(old, kb, nb, comp, lay)
        x, y = mb.Blob.load(old), mb.Blob.load(kb)
        assert not mb.stock_rules(y)
        ours = {p for ps in lay.filter_paths for p in ps} | set(lay.tap_paths)
        a, b = knobs_of(x), knobs_of(y)
        want = {(lay.slot_move.get(q, q) if q else 0, pid, kd): v for (q, pid, kd), v in a.items()}
        assert {k: v for k, v in b.items() if k[0] not in ours and k[0] != 0} == {k: v for k, v in want.items() if k[0]}, m.name
        assert {k: v for k, v in b.items() if k[0] == 0 and k[1] < m.ports} == {k: v for k, v in want.items() if not k[0]}
        assert [v[0][-2:] for v in b.values() if 25 in v[0]] == [[25, 26]] * (1 + m.folder + (m is sc.VINTAGE_ST))      # (Time)
        new4 = sc.apply_e4(e4, 900, lay)[0]
        mod, src = sc.verify_e4(e4, new4, 900, lay), pa.find_model(db, m.src)
        ps = {p["name"]: p for p in mod["params"]}
        names = [p["name"] for p in mod["params"]]
        assert names[lay.listen_index] == "KeyListen" and names[-2:] == ["SyncSelect1", "TempoSync1"]
        assert ps["Time"]["meta"] == next(p for p in src["params"] if p["name"] == "Time")["meta"]
        assert (src["meta"]["displayParamCount"], mod["meta"]["displayParamCount"]) == (str(shown), str(shown + 4))
        for p in src["params"]:
            assert [ps[p["name"]][k] for k in ("type", "slot", "min", "max", "default")] == [p[k] for k in ("type", "slot", "min", "max", "default")]


def test_db_pack(stock, built_sd):
    """The names go back to where Line 6 has them, over the dead copies; the Floor reads the same database; nothing of Line 6's lists moves.
    Without the packing the database does not fit its partition; a list in the part that goes is refused."""
    import db_pack
    import patch_amp as pa
    d, log_sc, _ = built_sd
    assert "model DB packed (NAM_DB_PACK): names back at 0x200" in log_sc
    e0 = pa.get_entry_swapped(pa.load_l6ia_from_any(str(stock))[0], 4)
    assert db_pack.pack(e0) == e0                                                              # (nothing added: nothing done)
    long4 = pa.get_entry_swapped(pa.load_l6ia_from_any(str(d / "f3.l6ia"))[0], 4)              # the flanger build's, not packed
    short4 = db_pack.pack(long4)
    a, b = db_pack.header(long4), db_pack.header(short4)
    assert (a[3], b[3]) == (0xcc400, 0x200) and len(long4) - len(short4) == a[6] - a[3] == a[6] - b[6] > 100000
    assert a[4:6] == b[4:6] and a[7:] == b[7:] and db_pack.pack(short4) == short4
    assert db_pack.contents(long4) == db_pack.contents(short4)
    moved = [k for k in range(a[8], a[3]) if long4[k] != short4[k]]                            # in Line 6's part: the groups' list offsets
    assert moved and {(k - a[8]) % 32 // 4 for k in moved} == {6} and moved[-1] < a[8] + 32 * a[9]
    final = pa.get_entry_swapped(pa.load_l6ia_from_any(str(d / "d5.l6ia"))[0], 4)
    assert db_pack.header(final)[3] == 0x200 and len(final) < 0xf0000 and "keyListenOutput" in pa.parse_entry3_full(final)["strings"]
    e = bytearray(long4)
    struct.pack_into("<I", e, a[6] + 56 * (a[7] - 1) + 44, 0x20000)                            # a model's knobs in the dead table
    with pytest.raises(AssertionError, match="lies in the part that goes"):
        db_pack.pack(bytes(e))
    r = subprocess.run([sys.executable, str(FLOOR / "stage_sidechain.py"), str(d / "b2.l6ia"), str(d / "never.l6ia")], capture_output=True,
                       text=True, env={**os.environ, **SD_ENV, "NAM_DB_PACK": "0"})
    assert r.returncode and "its partition holds" in r.stderr and not (d / "never.l6ia").exists()


# ---------------------------------------------------------------- DSP code we take is code nothing uses (2026-12-25)
def _stock_dsp(stock):
    import graph_lib as gl
    import patch_amp as pa
    data, _ = pa.load_l6ia_from_any(stock)
    e2 = sc.e2_payload(data)
    return data, e2, *gl.ldr_view(gl.e2_words(e2))


def test_types_we_take_are_unused(stock):
    """No graph and no model blob uses them. Up to 2026-12-25 only the graphs were asked: 0x20f, the ten wahs' filter
    (their blobs swap it in), went to ListenWrite, and every wah was broken in every build with Key Listen."""
    import graph_lib as gl
    import patch_amp as pa
    data, *_ = _stock_dsp(stock)
    sc.check_unused_types(data, True)
    w = gl.e2_words(pa.get_entry_swapped(data, 5))
    swaps = sc.swapped_types(w)
    assert 0x20f in swaps and not gl.users_of(gl.blob(w, 0), (0x20f,))
    names = {m['blob_index']: m['name'] for m in pa.parse_entry3_full(pa.get_entry_swapped(data, 4))['models']}
    assert len(swaps[0x20f]) == 20 and all(names[k].startswith("HD2_Wah") for k in swaps[0x20f])
    assert 0x128 not in swaps                                                                  # (the NAM kernel's)


@pytest.mark.parametrize("name, value", [("LW_ID", 0x20f), ("LR_ID", 0x412)])
def test_a_used_type_is_refused(stock, monkeypatch, name, value):
    import key_listen as kl
    data, *_ = _stock_dsp(stock)
    monkeypatch.setattr(kl, name, value)
    with pytest.raises(AssertionError):
        sc.check_unused_types(data, True)


def _run_primitive(pm, dm, row):
    """The primitive of a registry row on a sine, with non-zero coefficients: its 16 output words."""
    import math
    import ssim
    s = ssim.Sim()
    s.pm.update(pm)
    s.dm.update(dm)
    for k, v in ((5, 0), (6, 1), (7, 0xffffffff), (13, 0), (14, 1), (15, 0xffffffff)):
        s.set(0x20 + k, v)
    s.set(0x16, 0x9000)
    s.set(0x17, 0x9000)
    for k in range(32):
        s.dm[0x21000 + k] = ssim.f2b(0.1 * (k + 1)) if k < 9 else 0
        s.pm[0x22000 + k] = s.dm[0x22000 + k] = ssim.f2b(0.1 * (k + 1)) if k < 6 else 0
    for k in range(16):
        s.dm[0x24000 + k], s.dm[0x24010 + k] = ssim.f2b(math.sin(k / 3)), ssim.f2b(777.0)
    for reg, v in ((0x40, 0x21000), (0x41, 0x24000), (0x42, 0x24010), (0x48, 0x22000)):
        s.set(reg, v)
    s.call(dm[row + 5], limit=20000)
    return [s.dm[0x24010 + k] for k in range(16)]


@pytest.mark.parametrize("pairs, out", [(False, False), (False, True), (True, True)])
def test_only_our_code_changes(stock, pairs, out):
    """Entry 2 with the taps and Key Listen: the wahs' filter and V Tron's (0x449: Key Listen's code was in its, until
    2026-12-27) run as in stock, the instruction after KeyTap's 21 (0x46f's
    first, which 16 delays run: a zero until 2026-12-25) is stock's, and nothing else than our code and rows changed."""
    import graph_lib as gl
    import key_listen as kl
    _, e2, pm0, dm0 = _stock_dsp(stock)
    lay = sc.Layout(True, True, out=out, pairs=pairs)
    new = sc.apply_e2(e2, lay)[0]
    pm, dm = gl.ldr_view(gl.e2_words(new))
    assert pm[0x8d3d6] == pm0[0x8d3d6] == 0x0f3100000000
    assert _run_primitive(pm, dm, kl.WAH_REC) == _run_primitive(pm0, dm0, kl.WAH_REC)
    import ssim
    assert ssim.f2b(777.0) not in _run_primitive(pm, dm, kl.WAH_REC)
    changed = {a for a in pm0 if pm.get(a) != pm0[a]}
    areas = [*kl.AREA_CRC, (0x8d0a5, 0x8d0cb), (0x8d3c1, 0x8d3d6)]
    assert changed and set(pm) == set(pm0) and all(any(lo <= a < hi for lo, hi in areas) for a in changed)
    vtron = 0x200268
    assert dm[vtron] == 0x449 and [dm[vtron + k] for k in range(8)] == [dm0[vtron + k] for k in range(8)]
    assert ssim.f2b(777.0) not in _run_primitive(pm, dm, vtron) == _run_primitive(pm0, dm0, vtron)


def test_nothing_runs_the_code_listen_takes(stock):
    """Key Listen's second place (kl.AREA_R): no jump, call, loop end, vector, constant or data word of stock's DSP program leads
    there. The search itself: it finds the two primitives no graph uses, and none of the code that is known to run."""
    sys.path.insert(0, str(ROOT / "helix-floor" / "scripts"))
    import dsp_dead_code as dd
    import key_listen as kl
    dead = dd.unreached(stock)[0]
    assert set(range(*kl.AREA_R)) <= dead and set(range(*kl.AREA_W)) <= dead
    assert not dead & {a for lo, hi in kl.KEEP for a in range(lo, hi)}
    assert not dead & {0x8c51b, 0x8c522, 0x8e394, 0x8ded4, 0x8e48d, *range(0x8d793, 0x8d7c1)}     # the compiler's calls, the amps, 0x449


def test_a_word_outside_is_refused(stock):
    _, e2, *_ = _stock_dsp(stock)
    import graph_lib as gl
    import patch_amp as pa
    w = gl.e2_words(e2)
    _, fin = gl.ldr_blocks(w)
    words = [0x0f3100000001] * 21
    for pack, ok in ((sc.pack48, True), (pa.pack_init_l48, False)):
        w2 = w[:fin] + pack(0x8d3c1, words) + w[fin:]
        new = struct.pack('<%dI' % len(w2), *w2)
        code = {0x8d3c1 + k: x for k, x in enumerate(words)}
        if ok:
            sc.check_only_ours(e2, new, code, {})
        else:
            with pytest.raises(AssertionError):
                sc.check_only_ours(e2, new, code, {})


# ---------------------------------------------------------------- NAM_KEY_CUT_OFF (docs/KCO_TEST1.md)
CO_MODELS = [sc.MONO, sc.STEREO, sc.NOISE, sc.NOISE_ST, sc.COMP, sc.COMP_ST] + sc.ENVF + AH_MODELS + RK_MODELS + B3_MODELS + OD_MODELS + DF_MODELS + SD_MODELS


def test_cuts_leave_the_graph_at_off(stock):
    """All 38 key blocks: with both cuts Off and Key = Self the graph computes exactly the stock block's sound; a cut's port
    turns on its own filters, on every side, and nothing else. Without the flag the graphs are the old ones."""
    import graph_lib as gl
    import patch_amp as pa
    _, w, b0, db = ef_parts(stock)
    assert len(CO_MODELS) == 38
    sc.verify_donor_off(gl.blob(w, pa.find_model(db, sc.EQ_DONOR)['blob_index']))
    lays = [sc.Layout(True, True, True, m, True, True) for m in CO_MODELS]
    nb, comps = sc.add_composites(b0, lays)
    old_lays = [sc.Layout(True, True, True, m, True) for m in CO_MODELS]
    ob, old_comps = sc.add_composites(b0, old_lays)
    for lay, comp, before, old_comp in zip(lays, comps, old_lays, old_comps):
        m, (low, high) = lay.model, lay.cut_ports
        sc.verify_pairs(b0, nb, comp, lay)
        assert (lay.port, low, high) == (m.ports, m.ports + 1, m.ports + 2) and before.cut_ports == []
        assert (lay.cost, lay.types, lay.n_par) == (before.cost, before.types, before.n_par)
        own = set(range(m.ports))                                  # (the stock block's own ports: Autoswell's switch it out)
        for on in (set(), own):
            assert sc.walk(nb, comp, None, on)[0] == sc.walk(b0, m.comp, None, on)[0], m.name    # Off: no filter more
        key = {"L": "kL", "R": "kR"}
        both = sc.walk(nb, comp, key, own | {low, high})
        assert both == sc.walk(ob, old_comp, key, own), m.name                     # both on: as it was
        none, one = sc.walk(nb, comp, key, own), sc.walk(nb, comp, key, own | {low})
        added = [sum(s.count("eq(") for s in x) - sum(s.count("eq(") for s in none[0]) for x in (one[0], both[0])]
        assert 0 < added[0] * 2 == added[1], m.name
        r = [x for x in gl.table(nb, comp) if x[1] and sc.port_of(nb, x) >> 1 in (low, high)]
        assert [(x[0] + 1, sc.port_of(nb, x)) for x in r] == sorted(
            (p, 2 * port) for ps, port in zip(lay.filter_paths, (low, high)) for p in ps)
        assert {x[6] for x in r} == {sc.BIQUAD}


def test_cut_ports_hang_on_their_knobs(stock):
    """Each model blob's new nodes: the cut's knob -> the donor's comparisons -> the cut's root port, Off by default, and
    otherwise the old blob's writers. A wrong number, op or knob is refused."""
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    _, w, b0, db = ef_parts(stock)
    on = {64: lambda a, b: a > b, 68: lambda a, b: a == b, 88: lambda a, b: a or b, 78: lambda a: not a}
    for m in CO_MODELS:
        old = gl.blob(w, pa.find_model(db, m.src)['blob_index'])
        lay = sc.Layout(True, True, True, m, True, True)
        x = mb.Blob.load(sc.key_blob(old, m.comp, lay))
        assert not mb.stock_rules(x)
        sc.verify_cut_off(x, lay)
        got = sc.writers_of(x)
        cut = [g for g in got if g[0] == [0] and g[1] in lay.cut_ports and g[2] == 0]
        assert [(g[1], g[3]) for g in cut] == [(lay.cut_ports[0], [88]), (lay.cut_ports[1], [78])], m.name
        plain = sc.writers_of(mb.Blob.load(sc.key_blob(old, m.comp, sc.Layout(True, True, True, m, True))))
        assert [g for g in got if g not in cut] == plain, m.name
        assert [(x.value(r[2]), r[3]) for r in x.pins if x.value(r[0]) == [0] and r[3] == 2 and r[1] in lay.cut_ports] == [([0], 2)] * 2
        nodes, _ = gl.map_tables(x.pm)
        k = next(nd for nd in nodes if nd[3] == 64 and x.pm[nd[0]] == sc.F(20.0) and nd[2] >= len(nodes) - 14)
        keep, x.pm[k[0]] = x.pm[k[0]], sc.F(25.0)
        with pytest.raises(AssertionError):
            sc.verify_cut_off(x, lay)
        x.pm[k[0]] = keep
        sc.verify_cut_off(x, lay)
    # what the nodes say (64 >, 68 =, 88 or, 78 not: read from the donor, whose cuts are Off at 19.9 and 20100)
    for (tests, join), off, runs in ((sc.CUT_ON[0], 19.9, (20.0, 20.1, 1000.0)), (sc.CUT_ON[1], 20100.0, (20000.0, 19999.0, 1000.0))):
        says = lambda v: on[join](*[on[op](v, c) for op, c in tests])
        assert not says(off) and all(says(v) for v in runs)


def test_stereo_blocks_have_the_mono_links(stock, monkeypatch):
    """A knob that sets a kind of part in a mono block sets one or two such parts in the stereo one (one per side, or one for both), and no
    part of the stereo block has a knob set the mono one lacks. Two stock blocks break this, which comparing with stock can't show: 3-Band
    Comp (stage_3band_fix.py) and Transient Shaper, Attack and Sustain on the left side only (found on the unit, 2026-12-25)."""
    from collections import Counter
    import graph_lib as gl
    import model_blob as mb
    import patch_amp as pa
    import stage_3band_fix as fx
    _, w, b0, db = ef_parts(stock)

    def sets_of(m, fix=True):
        lay = sc.Layout(True, True, True, m, True, True)
        old = gl.blob(w, pa.find_model(db, m.src)["blob_index"])
        x = mb.Blob.load(sc.key_blob(fx.fix(old)[0] if m is sc.BAND3_ST and fix else old, m.comp, lay))
        name = dict(zip(sc.slots_of(lay), [p["name"] for p in pa.find_model(db, m.src)["params"]][:lay.n_top] + ["Key", "Low", "High", "Listen"] +
                        [p["name"] for p in pa.find_model(db, m.src)["params"]][lay.n_top:]))
        return Counter((lay.types[p - 1], pid, tuple(name[k] for k in sl)) for (p, pid, _), (sl, _) in knobs_of(x).items() if p)

    def odd(mono, stereo, fix=True):
        a, b = sets_of(mono), sets_of(stereo, fix)
        return sorted(k for k in a | b if b[k] not in (a[k], 2 * a[k]) or not a[k])
    pairs = list(zip(CO_MODELS[::2], CO_MODELS[1::2]))
    assert len(pairs) == 19 and all(a.title == b.title and (a.folder, b.folder) == (0, 1) for a, b in pairs)
    for a, b in pairs:                                 # (Scale, Spread: knobs only the stereo delays have, on the right side's time)
        left = [k for k in odd(a, b) if not (b.delays == 2 and b.cat == 6 and "Scale" in k[2])]
        assert left == [], (b.name, left)
    assert odd(sc.BAND3, sc.BAND3_ST, False) == [(sc.BIQUAD, 2, ("Lo X Freq",))]                # (and both faults do show here)
    monkeypatch.setattr(sc.TRANSIENT_ST, "links", ())
    assert odd(sc.TRANSIENT, sc.TRANSIENT_ST)[:1] == [(sc.LEVEL, 1, ())]


def test_folder_names_have_no_key():
    """The folder "Sidechain" lists the stock names, plus Stereo (the owner's, HGT1): the block's title says Key."""
    for m in CO_MODELS:
        assert m.title.endswith(" Key") and m.picker == m.title[:-len(" Key")] + " Stereo" * m.folder, m.name


def test_list_names_fit(stock, monkeypatch):
    """A list shows 16 characters of a name (stock has none longer); a longer one runs into the category's name (seen on the unit,
    2026-12-25). Every Sidechain block's list name fits, with Line 6's names, with the real-gear ones and with a long one of the user's own."""
    import csv
    import patch_amp as pa
    import stage_main as sm
    im = sm.Image(pa.get_entry_swapped(pa.load_l6ia_from_any(str(stock))[0], 0))
    lens = [len(im.rd(im.u32(sm.BLIST_PTR_TAB + 4 * i) + 48 * k + 14, 26).split(b"\0")[0]) for i in range(pa.E0_BLIST_SLOTS)
            if im.u32(sm.BLIST_PTR_TAB + 4 * i) for k in range(im.u32(sm.BLIST_CNT_TAB + 4 * i))]
    assert len(lens) > 1000 and max(lens) == sc.ITEM_MAX == 16
    monkeypatch.setattr(sc, "KEY_TITLE", True)
    real = {r["internal"]: r["real_name"] for r in csv.DictReader(open(FLOOR.parent / "names" / "real_names.csv", encoding="utf-8"))}

    def shown(m, name):
        class Menu:                                    # a menu with the one renamed item
            u32 = staticmethod(lambda va: 1)
            rd = staticmethod(lambda va, n: struct.pack("<IIiH", 1, 0, -1, m.src_pid or 0) + name.encode().ljust(34, b"\0"))
        return sc.names_in(Menu, sm, m)[0]
    for names in ({}, real):
        got = {m.pid: shown(m, names.get(m.src) or m.title[:-4]) for m in CO_MODELS}
        assert max(map(len, got.values())) <= sc.ITEM_MAX and all(got[m.pid].endswith((" Stereo", " St")) for m in CO_MODELS if m.folder)
        if names is not real:
            continue
        assert [got[p] for p in (518, 605, 416, 419, 425, 434, 443, 450, 454, 587)] == [
            "Hard Gate Stereo", "Noise Gate St", "Autoswell Stereo", "Xotic SP Comp St", "Dyna Comp Stereo", "TC 2290 Duck St", "Korg A3 Stereo",
            "Mu-Tron III St", "Dynamix Flngr St", "Trans Shaper St"]
    plain = {sc.list_name(m.title[:-4], m.folder): m.pid for m in CO_MODELS}
    assert [len(sc.list_name("Sixteen letters!", st)) for st in (0, 1)] == [16, 16]
    assert len(plain) == 38 and {"Rochester St", "Adriatic Swl St", "Vintage Swell St", "LA Studio St", "Ampeg Opto St", "Mystery Filt St", "Ducked Delay St"} <= set(plain)


def test_cut_off_needs_pairs():
    with pytest.raises(AssertionError):
        sc.Layout(True, True, True, sc.MONO, False, True)
