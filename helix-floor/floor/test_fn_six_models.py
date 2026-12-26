"""NAM Full with every NAM block (fn1_arm_facts.FN_ALL_BLOCKS): six models on the one host composite 0x6001C9, each tagged
by its member init P_LIM (instance word 16), and the settings around them, for both values of the switch.

- the tags: NAM A2 Lite LIM_TAG, NAM A2 Full and the engine FULL_TAG, NAM Pedal PED_TAG (LIM_TAG | 0xFE), NAM Lite 16
  LIM_TAG | 16, NAM Lite 14 LIM_TAG | 14, as nam_pedal / nam_floor5.LAYER_MODELS / fn6a_island define them; names,
  display names and preset ids as stage_main's NAM Pedal / NAM Lite n rows and fn1_arm_facts';
- the island's classification (fn6b_island's ISLAND code: FULL_TAG -> K_F, LIM_TAG's high 24 bits -> K_L, else
  silence; stage_model.island_kind on fn6b_island.island_equs): Lite, Pedal, Lite 16 and Lite 14 -> K_L, Full and the
  engine -> K_F; each built blob's member init carries its tag;
- the switch off: three models, the refusals as before (stage_model, stage_full.configure), fn1_arm_facts' check on
  the three ids only; on: six models, NAM Pedal / NAM Lite n allowed beside NAM Full, NAM_555 still refused, configure's
  extras Full, the engine, then the Pedal and the two Lite n rows;
- stage_model on the stock image's first stage (HX_FLOOR_HXF; skipped without it), NAM Full's settings: off, the output
  is the entry point's own; on, stage_model's image checks pass on six models, and models / blobs / symbols up to the
  engine are the off build's.
usage: python test_fn_six_models.py [-k name]   (run directly, as the other FN tests)"""
import atexit
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# NAM Full's stage settings (build_floor2's FN6B_ENV) before stage_full / fullnam_cost read them at import; the kernel
# module of stage_model's import is the plain one (the image checks take everything from the image)
for _k in [k for k in os.environ if k.startswith("NAM_")]:
    del os.environ[_k]
os.environ.update(NAM_FULL="1", NAM_FULL_COST="1", NAM_FN6A="1", NAM_FN6B="1", NAM_TABLES_SDRAM="1")
os.environ["NAM_LITE_POOL"] = "1"                # a lite profile's stage (fn_profile.LITE): the switch applies there only

from upstream import TOOLS  # noqa: E402
import stage_model as SM  # noqa: E402
import stage_full as SF  # noqa: E402
import fn1_arm_facts as F  # noqa: E402
import fn6a_island as FI  # noqa: E402
import fn6b_island as IB  # noqa: E402
import nam_pedal as NP  # noqa: E402
import nam_floor5 as N5  # noqa: E402
import nam_cost  # noqa: E402

PY = sys.executable
FN_STAGE_ENV = dict(NAM_KERNEL="nam_full2_floor", NAM_MAX_BLOCKS="16", NAM_FULL="1", NAM_FULL_COST="1", NAM_FN6A="1",
                    NAM_FN6B="1", NAM_TABLES_SDRAM="1", NAM_EP_AUTOLAT="1", NAM_EP_FIXB="1", NAM_LITE_POOL="1")
NEW = (("HD2_AmpNAMPedal", "NAM Pedal", "pedal"), ("HD2_AmpNAMLite16", "NAM Lite 16", "l16"),
       ("HD2_AmpNAMLite14", "NAM Lite 14", "l14"))
_CACHE = {}


class Skip(Exception):
    """A resource the test needs is not here (main prints SKIP and the reason; it is not a failure)."""


class Flag:
    """fn1_arm_facts.FN_ALL_BLOCKS set to `on` for the with-block (every reader takes the value when called)."""

    def __init__(self, on):
        self.on = on

    def __enter__(self):
        self.old, F.FN_ALL_BLOCKS = F.FN_ALL_BLOCKS, self.on

    def __exit__(self, *a):
        F.FN_ALL_BLOCKS = self.old


def raises(fn, *a):
    try:
        fn(*a)
    except AssertionError:
        return True
    return False


def island_kinds():
    """'F' / 'L' -> the island's call kind (K_F / K_L), from fn6b_island's equates."""
    eq = IB.island_equs(IB.KINDS_FN6B)
    return eq, {"F": eq["K_F"], "L": eq["K_L"]}


# ---------------------------------------------------------------------------------------------- pure
def test_switch_default_on():
    """The switch is on in the tree (a lite profile's build of NAM Full has the six models); off, the three-model one.
    It is one value, fn1_arm_facts', which stage_model and stage_full read when called (stage_model.FN_ALL_BLOCKS is
    that value too, never a copy); a build's blocks, symbols by name and info module room follow it."""
    assert F.FN_ALL_BLOCKS is True and SM.FN_ALL_BLOCKS is True
    assert SM.fn_all_blocks() is True and SF.fn_all_blocks() is True
    assert len(SF.fn6a_blocks()) == 6 and SF.fn6a_keys() == tuple(F.FN_ALL_PIDS)
    with Flag(False):
        assert F.FN_ALL_BLOCKS is False and SM.FN_ALL_BLOCKS is False
        assert SM.fn_all_blocks() is False and SF.fn_all_blocks() is False
        assert SF.fn6a_blocks() == SF.FN6A_BLOCKS == ((380, 3250), (383, 100), (517, 7500))   # (the Lite's 3250: image L's, a lite profile)
        assert SF.fn6a_keys() == tuple(F.fn6a_names()) == ("lite", "full", "engine")
    with Flag(True):
        assert SM.fn_all_blocks() is True and SF.fn_all_blocks() is True and SM.FN_ALL_BLOCKS is True
        assert SF.fn6a_keys() == tuple(F.fn6a_names()) == tuple(F.FN_ALL_PIDS)
        assert [p for p, _ in SF.fn6a_blocks()] == list(F.FN_ALL_PIDS.values())
        assert SF.fn6a_blocks()[3:] == tuple((r[2], r[3]) for r in SF.fn_all_rows())
        no_full = {k: v for k, v in os.environ.items() if k != "NAM_FULL"}    # a build without NAM Full: never
        assert no_full.get("NAM_LITE_POOL") == "1" and os.environ.get("NAM_FULL") == "1" and F.fn_all_blocks(os.environ)
        for env in ({}, dict(os.environ, NAM_FN_FULL_ONLY="1"), no_full, dict(os.environ, NAM_FULL="0"),
                    {"NAM_LITE_POOL": "1", "NAM_STORE_LITE": "1"}):   # (the fallback profile: never, whatever the constant)
            assert F.fn_all_blocks(env) is False, env
        pool = os.environ.pop("NAM_LITE_POOL")
        try:
            assert not SM.fn_all_blocks() and not SF.fn_all_blocks() and SM.fn6a_model_list() == SM.FN6A_MODELS
            assert SF.fn6a_keys() == tuple(F.fn6a_names()) == ("lite", "full", "engine")
        finally:
            os.environ["NAM_LITE_POOL"] = pool
        SM.FN_ALL_BLOCKS = True                              # (stage_model's name is not the switch: refused)
        try:
            assert raises(SM.fn_all_blocks)
        finally:
            del SM.FN_ALL_BLOCKS
    src = open(os.path.join(HERE, "stage_full.py"), encoding="utf-8").read()
    assert "import ast" not in src and "import stage_model" not in src      # (stage_main's process never loads it)


def test_tags_match_the_tree():
    """The six models' names, display names and tags are the tree's: nam_pedal (PED_TAG, LIM_TAG, P_LIM), fn6a_island
    (FULL_TAG, LIM_TAG, P_LIM), nam_floor5.LAYER_MODELS (NAM Lite n: LIM_TAG | n); the ids are stage_main's / KTAB's."""
    with Flag(False):
        assert SM.fn6a_model_list() == SM.FN6A_MODELS and len(SM.FN6A_MODELS) == 3
    with Flag(True):
        six = SM.fn6a_model_list()
    assert six[:3] == SM.FN6A_MODELS and len(six) == 6
    assert (SM.FN6A_P_LIM, SM.FN6A_LIM_TAG, SM.FN6A_FULL_TAG) == (NP.P_LIM, NP.LIM_TAG, FI.FULL_TAG)
    assert SM.FN6A_PED_TAG == NP.PED_TAG == NP.LIM_TAG | 0xFE == 0x4E4C00FE
    want = [(NEW[0][0], NEW[0][1], NP.PED_TAG)] + [(n, d, NP.LIM_TAG | k) for n, d, k in N5.LAYER_MODELS]
    assert list(six[3:]) == want, six[3:]
    assert [(n, d) for n, d, _ in six[3:]] == [(n, d) for n, d, _ in NEW]
    assert six[4][2] == 0x4E4C0010 and six[5][2] == 0x4E4C000E
    assert F.FN_ALL_PIDS == dict(F.FN6A_PIDS, pedal=768, l16=516, l14=572)
    assert {k: F.FN_ALL_NAMES[k] for _, _, k in NEW} == {k: n for n, _, k in NEW}
    import ir_filter
    import nam_title
    assert {F.FN_ALL_PIDS[k] for k in ("lite", "full", "pedal", "l16", "l14")} == set(ir_filter.KTAB)
    assert (F.FN_ALL_PIDS["l16"], F.FN_ALL_PIDS["l14"], F.FN_ALL_PIDS["pedal"]) == \
        (nam_title.LITE_PIDS["L16"], nam_title.LITE_PIDS["L14"], nam_title.LITE_PIDS["PEDAL"])


def test_stage_main_rows():
    """stage_main's NAM Pedal / NAM Lite n rows (name, display, preset id) are the six-model build's, read from its
    source (importing it here would run its NAM Full settings)."""
    src = open(os.path.join(HERE, "stage_main.py"), encoding="utf-8").read()
    assert "PEDAL_NAME, PEDAL_DISPLAY, PEDAL_COST, PEDAL_PID = 'HD2_AmpNAMPedal', 'NAM Pedal'," in src
    assert "('HD2_AmpNAMLite16', 'NAM Lite 16', 516," in src and "('HD2_AmpNAMLite14', 'NAM Lite 14', 572," in src
    assert "nam_cost.DEFAULTS[\"NAM_PEDAL_COST\"])), 768" in src


def test_island_classifies():
    """The island's classify (fn6b_island.island_code, mirrored by stage_model.island_kind) on each tag: the code's
    sequence is the mirror's; Lite / Pedal / Lite 16 / Lite 14 -> K_L, Full / engine -> K_F, an unknown tag silent."""
    code = IB.island_code()
    seq = ["R0 = DM(P_LIM, I0);", "R1 = FULL_TAG;", "COMP(R0, R1);", "R1 = K_F;", "IF EQ JUMP isl_k;",
           "R0 = LSHIFT R0 BY -8;", "R2 = LIM_HI;", "COMP(R0, R2);", "R1 = K_L;", "IF NE JUMP ISL_SIL;"]
    at = code.index("ISLAND:")
    for s in seq:
        at = code.index(s, at) + len(s)
    eq, kinds = island_kinds()
    assert (eq["P_LIM"], eq["FULL_TAG"], eq["LIM_HI"]) == (SM.FN6A_P_LIM, SM.FN6A_FULL_TAG, SM.FN6A_LIM_TAG >> 8)
    with Flag(True):
        got = {n: SM.island_kind(t, eq) for n, _, t in SM.fn6a_model_list()}
    assert got == {"HD2_AmpNAMLite": "L", "HD2_AmpNAMA2Full": "F", "HD2_AmpNAMEngine": "F", "HD2_AmpNAMPedal": "L",
                   "HD2_AmpNAMLite16": "L", "HD2_AmpNAMLite14": "L"}, got
    assert kinds[SM.island_kind(NP.PED_TAG, eq)] == eq["K_L"] and kinds[SM.island_kind(NP.LIM_TAG | 16, eq)] == eq["K_L"]
    assert SM.island_kind(0x4E4D0000, eq) == "unknown" and SM.island_kind(None, eq) == "unknown"
    assert SM.fn6a_expected_kind(NP.PED_TAG) == "L" and SM.fn6a_expected_kind(SM.FN6A_FULL_TAG) == "F"


def test_exclusions():
    """stage_model's refusals beside NAM Full: off, NAM Pedal / NAM Lite n (MULTI), the GR meter and NAM_555; on, only
    the GR meter and NAM_555 (the GR meter's blob takes no member init). MULTI's own refusals are unchanged."""
    ex = SM.fn6a_exclusions
    for on in (False, True):
        with Flag(on):
            assert not raises(ex, True, False, False, False) and not raises(ex, False, True, True, True)
            assert raises(ex, True, False, True, False) and raises(ex, True, False, False, True)
            assert raises(ex, True, True, False, False) is (not on)


def configure(pedal=False, layers=False, e555=False):
    return SF.configure(pedal, layers, e555, SF.FN6A_COSTS["lite"], "NAM A2 Lite", F.FN6A_LITE_NAME,
                        [r for r, on in ((PEDAL_ROW, pedal), (L16_ROW, layers), (L14_ROW, layers)) if on])


PEDAL_ROW = ("HD2_AmpNAMPedal", "NAM Pedal", 768, nam_cost.DEFAULTS["NAM_PEDAL_COST"])
L16_ROW = ("HD2_AmpNAMLite16", "NAM Lite 16", 516, nam_cost.DEFAULTS["NAM_LITE16_COST"])
L14_ROW = ("HD2_AmpNAMLite14", "NAM Lite 14", 572, nam_cost.DEFAULTS["NAM_LITE14_COST"])


def test_configure():
    """stage_full.configure: off, the extras are Full and the engine and NAM Pedal / NAM Lite n / NAM_555 are refused;
    on, Full, the engine (cave_items reads them as extras 0 and 1), then the Pedal, Lite 16 and Lite 14 rows whatever
    NAM_PEDAL / NAM_LAYERS say, and only NAM_555 refused; the three rows' costs are nam_cost.DEFAULTS' (a cost variable
    naming another value is refused; off, the rows are not built and the variables are not read)."""
    full_engine = [(F.FN6A_FULL_NAME, "NAM A2 Full", 383, 100, False, None),
                   (F.FN6A_ENGINE_NAME, SF.FN6A_ENGINE_DISPLAY, 517, 7500, True, 1)]
    with Flag(False):
        assert configure() == ("NAM A2 Lite", full_engine)
        assert raises(configure, True) and raises(configure, False, True) and raises(configure, False, False, True)
    with Flag(True):
        six = ("NAM A2 Lite", full_engine + [PEDAL_ROW, L16_ROW, L14_ROW])
        assert configure() == six and configure(True) == six and configure(False, True) == six \
            and configure(True, True) == six
        assert raises(configure, False, False, True)
        bad = ("HD2_AmpNAMPedal", "NAM Pedal", 768, 1)                     # a cost the build does not give it
        assert raises(SF.configure, True, False, False, 3250, "NAM A2 Lite", F.FN6A_LITE_NAME, [bad])
        for var in ("NAM_PEDAL_COST", "NAM_LITE16_COST", "NAM_LITE14_COST"):    # a cost variable left in the shell
            assert var not in os.environ, var
            try:
                os.environ[var] = str(nam_cost.DEFAULTS[var] - 1)
                assert raises(SF.configure, False, False, False, 3250, "NAM A2 Lite", F.FN6A_LITE_NAME, []), var
                os.environ[var] = str(nam_cost.DEFAULTS[var])                   # (the default by name: the same build)
                assert configure() == six
            finally:
                del os.environ[var]
        names = [x[0] for x in six[1][2:]]
    with Flag(True):
        assert names == [n for n, _, _ in SM.fn6a_model_list()[3:]]


def test_pids_check():
    """fn1_arm_facts.fn6a_check: the three ids (FN6A_PIDS) or the six (FN_ALL_PIDS); a symbol dict of any size with
    distinct symbols."""
    syms3 = dict(lite=0x1094, full=0x1097, engine=0x1099)
    F.fn6a_check(syms3, dict(F.FN6A_PIDS))
    F.fn6a_check(dict(syms3, pedal=0x109B, l16=0x109D, l14=0x109F), dict(F.FN_ALL_PIDS))
    assert raises(F.fn6a_check, syms3, dict(F.FN6A_PIDS, lite=381))
    assert raises(F.fn6a_check, syms3, dict(F.FN_ALL_PIDS, l14=573))
    assert raises(F.fn6a_check, dict(syms3, pedal=0x1097), None)
    assert raises(F.fn6a_check, syms3, dict(F.FN_ALL_PIDS))                  # six ids for three symbols


def test_six_models_tags():
    """The blobs stage_model builds for the six (on the stock image's parameters): each one's member init row is
    {path [2], pid P_LIM, its tag}, its tag classifies as the island's kind for it (PED_TAG and LIM_TAG | 16 -> K_L),
    and each blob is on composite 0x6001C9. Off, the same function builds the three blobs it always did."""
    nam = stock_nam()
    eq, kinds = island_kinds()
    with Flag(False):
        three = SM.fn6a_blobs(nam)
    with Flag(True):
        six = SM.fn6a_blobs(nam)
        models = SM.fn6a_model_list()
    assert len(three) == 3 and six[:3] == three and len(six) == 6
    for (name, _, tag), b in zip(models, six):
        assert SM.blob_tag(b) == tag, name
        assert [r for r in SM.blob_rows(b) if r[1] == SM.FN6A_P_LIM] == [((2,), SM.FN6A_P_LIM, (tag,), 2)], name
        assert b[3] == 1 and b[b[2] + 1] == SM.FN6A_COMPOSITE, name
        k = SM.island_kind(SM.blob_tag(b), eq)
        assert kinds[k] == (eq["K_F"] if tag == SM.FN6A_FULL_TAG else eq["K_L"]), (name, k)
    assert kinds[SM.island_kind(SM.blob_tag(six[3]), eq)] == eq["K_L"]            # NAM Pedal: PED_TAG -> K_L
    assert kinds[SM.island_kind(SM.blob_tag(six[4]), eq)] == eq["K_L"]            # NAM Lite 16: LIM_TAG | 16 -> K_L
    assert len({tuple(b) for b in six[3:]} | {tuple(six[0])}) == 4                 # (each differs in its tag word)


# ---------------------------------------------------------------------------------------------- stage_model, built
def stock():
    p = os.environ.get("HX_FLOOR_HXF")
    if not p or not os.path.exists(p):
        raise Skip("HX_FLOOR_HXF (the stock .hxf) is not set")
    return p


def stage_s1():
    """The stock image's first stage (hxf unpack, stage_slots2), once per run, in a temporary folder."""
    if "s1" not in _CACHE:
        d = tempfile.mkdtemp(prefix="fn_six_models_")
        _CACHE["dir"] = d
        atexit.register(shutil.rmtree, d, ignore_errors=True)                    # (main() deletes it too; pytest does not run main)
        s0, s1 = os.path.join(d, "s0.l6ia"), os.path.join(d, "s1.l6ia")
        env = clean_env(NAM_KERNEL="nam_floor5", NAM_MAX_BLOCKS="16")
        run([PY, os.path.join(TOOLS, "hxf.py"), "unpack", stock(), s0], env)
        run([PY, os.path.join(HERE, "stage_slots2.py"), s0, s1], env)
        os.remove(s0)
        _CACHE["s1"] = s1
    return _CACHE["s1"]


def stock_nam():
    """nam_params of the stock image (the parameters every NAM model's blob is built from)."""
    if "nam" not in _CACHE:
        import patch_amp as pa
        data = pa.load_l6ia_from_any(stock())[0]
        db = pa.get_entry_swapped(data, SM.E_DB)
        _CACHE["nam"] = pa.nam_params(db, pa.parse_entry3_full(db))
    return _CACHE["nam"]


def clean_env(**kv):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("NAM_", "FN6"))}
    env.update(PYTHONUTF8="1", **kv)
    return env


def run(cmd, env):
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, cwd=HERE)
    assert r.returncode == 0, f"{cmd[1:3]} failed:\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}"
    return r.stdout


RUN_WITH = ("import sys; sys.path.insert(0, {here!r}); import fn1_arm_facts as f; f.FN_ALL_BLOCKS = {on}; "
            "import stage_model as m; "
            "sys.argv = ['stage_model.py', {src!r}, {out!r}]; m.main()")


def stage_model(on):
    """stage_model.py on s1 with NAM Full's settings: on None, the entry point itself; on False / True, main() with
    FN_ALL_BLOCKS set. -> (output path, stdout)."""
    key = f"s2_{on}"
    if key not in _CACHE:
        s1 = stage_s1()
        out = os.path.join(_CACHE["dir"], f"{key}.l6ia")
        env = clean_env(**FN_STAGE_ENV)
        if on is None:
            log = run([PY, os.path.join(HERE, "stage_model.py"), s1, out], env)
        else:
            log = run([PY, "-c", RUN_WITH.format(here=HERE, on=on, src=s1, out=out)], env)
        _CACHE[key] = (out, log)
    return _CACHE[key]


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()


def test_stage_model_off():
    """The entry point (the tree's switch, on) writes main()'s bytes with FN_ALL_BLOCKS True; off: three models, the
    three FN6a lines."""
    plain, log = stage_model(None)
    on, log_on = stage_model(True)
    off, log = stage_model(False)
    assert md5(plain) == md5(on) and log_on.replace(on, plain) == stage_model(None)[1]
    with Flag(False):
        facts = SM.fn6a_model_checks(off)
    assert list(facts["MODELS"]) == [n for n, _, _ in SM.FN6A_MODELS]
    assert [facts["MODELS"][n]["symbol"] for n, _, _ in SM.FN6A_MODELS] == ["0x1094", "0x1097", "0x1099"]
    assert log.count("model DB (FN6a):") == 3 and "groups [48, 49, 51] end [863, 864, 865]" in log


def test_stage_model_on():
    """On: six models on composite 0x6001C9 (models 866..868 the Pedal, Lite 16, Lite 14), stage_model's image checks
    pass with six (blobs, tags, island kinds, groups 48 / 49 / 51 end 863..868); Blob 0, blobs 1..865 and the records
    and symbols of 863..865 are the off build's."""
    import patch_amp as pa
    off, _ = stage_model(False)
    on, log = stage_model(True)
    with Flag(True):
        facts = SM.fn6a_model_checks(on)
        models = SM.fn6a_model_list()
    assert list(facts["MODELS"]) == [n for n, _, _ in models]
    eq, kinds = island_kinds()
    for k, (name, disp, tag) in enumerate(models):
        f = facts["MODELS"][name]
        assert (f["model"], f["blob"], f["display"], f["tag"]) == (863 + k, 863 + k, disp, f"{tag:#010x}"), f
        assert kinds[f["island_kind"]] == (eq["K_F"] if tag == SM.FN6A_FULL_TAG else eq["K_L"]), f
    assert facts["TAGS"]["PED_TAG"] == "0x4e4c00fe"
    assert [facts["MODELS"][n]["symbol"] for n, _, _ in models[:3]] == ["0x1094", "0x1097", "0x1099"]
    assert len({f["symbol"] for f in facts["MODELS"].values()}) == 6
    assert log.count("model DB (FN6a):") == 6 and "end [863, 864, 865, 866, 867, 868]" in log
    d_off, d_on = pa.load_l6ia_from_any(off)[0], pa.load_l6ia_from_any(on)[0]
    gl_off, gl_on = pa.get_entry_swapped(d_off, SM.E_GL), pa.get_entry_swapped(d_on, SM.E_GL)
    assert SM._blob0_tail(gl_off)[1] == SM._blob0_tail(gl_on)[1]
    w0, l0, o0 = SM._blob0_tail(gl_off)
    w1, l1, o1 = SM._blob0_tail(gl_on)
    assert w0[o0: o0 + l0] == w1[o1: o1 + l1], "Blob 0 differs"
    # Blob 0 (and the Full table in it, which the unit reads from its eMMC sector) is at the three-model place: the
    # three more directory pairs are paid for with six words of the dead stock directory (stage_model.pin_blob0)
    assert o0 == o1 == w1[4] == w1[3] + 2 * 869 and w1[3] == w0[3] - 6 and len(w1) == w1[5], (hex(o0), hex(o1))
    dead0, dead1 = SM.entry5_dead(gl_off), SM.entry5_dead(gl_on)
    assert len(dead0) == len(dead1) == 1 and dead0[0][0] == dead1[0][0] == 6 and dead1[0][1] == dead0[0][1] - 6
    for i in range(1, 866):
        assert SM._blob(gl_off, i) == SM._blob(gl_on, i), f"blob {i} differs"
    m_off = pa.parse_entry3_full(pa.get_entry_swapped(d_off, SM.E_DB))["models"]
    m_on = pa.parse_entry3_full(pa.get_entry_swapped(d_on, SM.E_DB))["models"]
    for i in range(866):
        a, b = m_off[i], m_on[i]
        assert (a["name"], a["displayName"], a["model_id"], a["blob_index"], a["words"][2], a["meta"]) == \
            (b["name"], b["displayName"], b["model_id"], b["blob_index"], b["words"][2], b["meta"]), i
    assert pa.get_entry_swapped(d_off, SM.E_E2) == pa.get_entry_swapped(d_on, SM.E_E2), "Entry 2 differs"
    with Flag(True):
        SM.fn6a_model_checks(on, ref=None)
    with Flag(False):
        assert raises(SM.fn6a_model_checks, on)                     # off, six models are not the three-model image


TESTS = [test_switch_default_on, test_tags_match_the_tree, test_stage_main_rows, test_island_classifies,
         test_exclusions, test_configure, test_pids_check, test_six_models_tags, test_stage_model_off,
         test_stage_model_on]


def main():
    sel = sys.argv[sys.argv.index("-k") + 1] if "-k" in sys.argv else None
    ok = bad = skipped = 0
    try:
        for t in TESTS:
            if sel and sel not in t.__name__:
                continue
            try:
                t()
                print(f"PASS {t.__name__}")
                ok += 1
            except Skip as e:
                print(f"SKIP {t.__name__}: {e}")
                skipped += 1
            except Exception as e:                       # noqa: BLE001
                import traceback
                traceback.print_exc()
                print(f"FAIL {t.__name__}: {e!r}")
                bad += 1
    finally:
        if "dir" in _CACHE:
            shutil.rmtree(_CACHE["dir"], ignore_errors=True)
    print(f"{ok} passed, {bad} failed" + (f", {skipped} skipped" if skipped else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
