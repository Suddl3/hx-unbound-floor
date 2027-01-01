"""The stock stereo 3-Band Comp's fix (helix-floor/floor/stage_3band_fix.py, helix-floor/docs/STOCK_3BAND.md)."""
import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "helix-floor" / "floor"), str(ROOT / "tools")]


@pytest.fixture(scope="module")
def stock():
    path = os.environ.get("HX_FLOOR_HXF")
    if not path:
        pytest.skip("HX_FLOOR_HXF is not set")
    import patch_amp as pa
    return pa.load_l6ia_from_any(path)[0]


def filters_on(words, slot, param):
    """The paths of the DSP parts whose parameter `param` hangs on the knob of preset slot `slot`, repeats kept. A model's blob holds
    a knob map at word 6: writers of 10 words (its first: the place of a path and a parameter), links of 4 (from, to), knobs of 4 (its
    writer, _, slot). A path is a reference to a counted array."""
    pm = words[words[6]: words[6] + words[7]]
    path = lambda at: words[at + 1: at + 1 + words[at]]
    writers = [pm[pm[0] + 10 * k: pm[0] + 10 * k + 10] for k in range(pm[18])]
    links = [pm[pm[4] + 4 * k: pm[4] + 4 * k + 4] for k in range(pm[20])]
    knob = {pm[pm[6] + 4 * k] for k in range(pm[21]) if pm[pm[6] + 4 * k + 2] == slot}
    return sorted(path(pm[w[0]])[0] for k, w in enumerate(writers) if w[3] == 1 and pm[w[0] + 1] == param and
                  any(e[1] == k and e[0] in knob for e in links))


@pytest.mark.firmware
def test_one_word_of_the_stereo_blob(stock):
    """Entry 5 changes by the one word, in the stereo block's own blob; what is fixed already is refused."""
    import l6ia
    import patch_amp as pa
    import stage_3band_fix as fx
    old, at, n = fx.place(stock)
    new = fx.apply(stock)
    word = at + 4 * fx.WORD
    assert at < word < at + n and new[:word] == old[:word] and new[word + 4:] == old[word + 4:]
    assert struct.unpack_from("<I", old, word) == (fx.WRONG,) and struct.unpack_from("<I", new, word) == (fx.RIGHT,)
    fixed, _, _ = l6ia.rebuild_archive(stock, {fx.E_GL: new})
    assert fx.digest(*fx.place(fixed)) == fx.FIXED and pa.get_entry_swapped(fixed, fx.E_GL) == new
    with pytest.raises(AssertionError):
        fx.apply(fixed)


@pytest.mark.firmware
def test_lo_x_freq_reaches_every_filter(stock):
    """Lo X Freq (slot 4) sets the frequency (parameter 2) of four filters a side: 17, 18, 28, 29 left and 22, 23, 31, 32 right.
    In stock the left low band's first one (28) has none, and the right one's (31) has two."""
    import stage_3band_fix as fx
    def of(e5, at, n):
        return filters_on(struct.unpack_from(f"<{n // 4}I", e5, at), 4, 2)
    old, at, n = fx.place(stock)
    assert of(old, at, n) == [17, 18, 22, 23, 29, 31, 31, 32]
    assert of(fx.apply(stock), at, n) == [17, 18, 22, 23, 28, 29, 31, 32]
