"""The FN6c 0x4f table (unbound_info.table_fn6c: the base table's blocks and feat, the FN6c switches, "ver", the store
map, the "mf" head) fits its slot (stage_full.TABLE_SLOT, the most the builder may write) for every build: every subset
of unbound_info.FEATURES, with and without store_debug (the debug twin's), with NAM Full's three blocks and the store map.
The headroom of the worst case is printed; a new feat name or store key that breaks the slot fails here, not in a build."""
import itertools
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "helix-floor/floor")]
import nam_store  # noqa: E402
import stage_full  # noqa: E402
import unbound_info  # noqa: E402

FULL_BLOCKS = [(380, 3600), (383, 100), (517, 7500)]          # the Lite, the Full and its engine (stage_main's extras)
SIX_MODELS = FULL_BLOCKS + [(768, 3600), (516, 3600), (572, 3600)]    # six NAM models on one build (7 B a block)
FN6C_ON = {"NAM_AFB": "1", "NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1"}


def feat_of(names):
    """The base feat list table() writes for a build with these FEATURES on (its order)."""
    return [n for n, _ in unbound_info.FEATURES if n in names]


def test_every_feature_mix_fits_the_slot():
    names = [n for n, _ in unbound_info.FEATURES]
    worst = (0, None)
    n = 0
    for k in range(len(names) + 1):
        for subset in itertools.combinations(names, k):
            for debug in (False, True):
                env = dict(FN6C_ON, **({"NAM_STORE_DEBUG": "1"} if debug else {"NAM_RELEASE": "1"}))
                raw = unbound_info.table_fn6c(FULL_BLOCKS, feat_of(subset), nam_store.store_table(), env)
                assert len(raw) <= unbound_info.MAX_TABLE <= stage_full.TABLE_SLOT, (subset, debug, len(raw))
                worst = max(worst, (len(raw), (subset, debug)))
                n += 1
    assert n == 2 ** (len(names) + 1)
    print(f"{n} tables; the largest {worst[0]} B of {stage_full.TABLE_SLOT} ({stage_full.TABLE_SLOT - worst[0]} B left): "
          f"{worst[1]}")


def test_six_model_table_with_kinds_fits():
    """Six NAM model blocks (7 B a block) with the store map's kinds marker: the table of a build with the lite store.
    Every feature but "pair" it is 223 B (the debug twin's switches); with "pair" too it is 228 B. Both are over the
    plain table's limit (MAX_TABLE) and fit MAX_TABLE_LITE and its slot. The plain table (no kinds marker: the Full-only
    profile) keeps its limit of 208 B and its slot, which the three-block table fits."""
    names = [n for n, _ in unbound_info.FEATURES]
    env = dict(FN6C_ON, NAM_STORE_DEBUG="1")
    lite_store = nam_store.store_table(True)
    no_pair = unbound_info.table_fn6c(SIX_MODELS, feat_of([n for n in names if n != "pair"]), lite_store, env)
    with_pair = unbound_info.table_fn6c(SIX_MODELS, feat_of(names), lite_store, env)
    assert len(no_pair) + 5 == len(with_pair)                      # ("pair": fixstr 1 + 4)
    assert unbound_info.MAX_TABLE < len(no_pair) < len(with_pair) <= unbound_info.MAX_TABLE_LITE, \
        (len(no_pair), len(with_pair))
    assert unbound_info.max_table(lite_store) == unbound_info.MAX_TABLE_LITE <= stage_full.table_slot(True)
    plain = unbound_info.table_fn6c(FULL_BLOCKS, feat_of(names), nam_store.store_table(), env)
    assert len(plain) <= unbound_info.max_table(nam_store.store_table()) == unbound_info.MAX_TABLE <= stage_full.TABLE_SLOT
    assert (unbound_info.MAX_TABLE, unbound_info.MAX_TABLE_LITE) == (stage_full.TABLE_SLOT, stage_full.TABLE_SLOT_LITE) \
        == (208, 256)


def test_six_blocks_rooms_in_the_hole(monkeypatch):
    """NAM Full with every NAM block (fn1_arm_facts.FN_ALL_BLOCKS): the rooms that grow in the tables' hole. The info
    module's room is sized from the block list in force (stage_full.fn6a_blocks: 404 B for the three, 428 B for the six:
    21 B of table, word aligned); PRE with the Lite kind's other symbols is 132 B longer (fullnam_cost.pre_kind), and
    fullnam_route.fn6a_place puts every module after it 132 B higher; the FN6c table of the six blocks at their real
    costs fits the lite slot with every feature on."""
    import fn1_arm_facts as F
    import fullnam_route
    assert F.FN_ALL_BLOCKS is True                           # (the tree's value)
    monkeypatch.setattr(F, "FN_ALL_BLOCKS", False)
    assert stage_full.fn6a_blocks() == tuple(FULL_BLOCKS) and fullnam_route.info_room() == 404
    three = dict(F.FN6A_SYMBOLS)
    six = dict(three, pedal=0x109B, l16=0x109D, l14=0x109F)
    p3 = fullnam_route.fn6a_place(three, 383, 517)
    monkeypatch.setattr(F, "FN_ALL_BLOCKS", True)
    monkeypatch.delenv("NAM_FN_FULL_ONLY", raising=False)
    monkeypatch.delenv("NAM_LITE_POOL", raising=False)
    assert stage_full.fn6a_blocks() == tuple(FULL_BLOCKS) and fullnam_route.info_room() == 404   # (the fallback profile)
    monkeypatch.setenv("NAM_LITE_POOL", "1")
    monkeypatch.delenv("NAM_FULL", raising=False)            # (the lite store in a build without NAM Full: three)
    assert stage_full.fn6a_blocks() == tuple(FULL_BLOCKS) and fullnam_route.info_room() == 404
    monkeypatch.setenv("NAM_FULL", "1")                      # NAM Full in a lite profile (fn1_arm_facts.fn_all_blocks)
    blocks = stage_full.fn6a_blocks()
    assert [p for p, _ in blocks] == [380, 383, 517, 768, 516, 572] and stage_full.fn6a_keys() == tuple(six)
    assert fullnam_route.info_room() == 428
    p6 = fullnam_route.fn6a_place(six, 383, 517)
    assert (p3["route"] - p3["pre"], p6["route"] - p6["pre"]) == (784, 916)
    assert (p6["guard"], p6["pre"]) == (p3["guard"], p3["pre"]) and p6["lock"] == p3["lock"] + 132
    names = [n for n, _ in unbound_info.FEATURES]
    for debug in (False, True):
        env = dict(FN6C_ON, **({"NAM_STORE_DEBUG": "1"} if debug else {"NAM_RELEASE": "1"}))
        raw = unbound_info.table_fn6c(blocks, feat_of(names), nam_store.store_table(True), env)
        assert len(raw) <= unbound_info.MAX_TABLE_LITE == stage_full.table_slot(True), (debug, len(raw))
    base = unbound_info.table(blocks, {flag: "1" for _, flag in unbound_info.FEATURES})
    assert len(base) <= unbound_info.MAX_TABLE


LITE_BLOCKS = ([(380, 3250)], [(380, 3250), (768, 750), (516, 2800), (572, 2575)])   # the builder's NAM A2 Lite; with P
STORE_ON = {"NAM_STORE_CMD": "1", "NAM_STORE_EMMC": "1", "NAM_STORE_LITE": "1"}


def test_store_builds_fit_the_slot():
    """The store's builds without NAM Full (stage_store: no "afb", the builder's NAM blocks, with and without the Pedal
    and the Lite blocks; the `store` map with the kinds marker; with and without store_debug, the debug twin's) fit
    stage_store's slot, the lite table's (as NAM Full's with NAM_STORE_LITE), for every subset of FEATURES."""
    import stage_store
    assert stage_store.TABLE_SLOT == stage_full.TABLE_SLOT_LITE >= unbound_info.MAX_TABLE_LITE
    names = [n for n, _ in unbound_info.FEATURES]
    worst = 0
    for blocks in LITE_BLOCKS:
        for k in range(len(names) + 1):
            for subset in itertools.combinations(names, k):
                for debug in (False, True):
                    env = dict(STORE_ON, **({"NAM_STORE_DEBUG": "1"} if debug else {"NAM_RELEASE": "1"}))
                    raw = unbound_info.table_fn6c(blocks, feat_of(subset), nam_store.store_table(True), env)
                    assert len(raw) <= unbound_info.MAX_TABLE_LITE <= stage_store.TABLE_SLOT, (blocks, subset, len(raw))
                    worst = max(worst, len(raw))
    print(f"the store's builds: the largest table {worst} B of {stage_store.TABLE_SLOT}")
