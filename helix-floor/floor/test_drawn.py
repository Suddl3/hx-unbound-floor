"""auto/drawn.py: the pictures a send has drawn are kept on the PC, and never stand for another picture."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "auto"))
import drawn  # noqa: E402


@pytest.fixture
def kept(tmp_path):
    return str(tmp_path / "sent.json.drawn")


def draw(path, files, how=("cutout", 240)):
    """{file: bytes}, [the files that were drawn]: one send's pictures."""
    store, made = drawn.Drawn(path), []

    def make(file):
        made.append(file.name)
        return b"drawn " + file.read_bytes() * 50
    got = {file.name: store.get(str(file), list(how), lambda: make(file)) for file in files}
    store.keep()
    return got, made


@pytest.fixture
def files(tmp_path):
    for name in "abc":
        (tmp_path / name).write_bytes(name.encode() * 9)
    return [tmp_path / name for name in "abc"]


def test_only_a_new_picture_is_drawn(kept, files):
    first, made = draw(kept, files)
    assert made == ["a", "b", "c"]
    assert draw(kept, files) == (first, [])
    files[1].write_bytes(b"another picture under the same name")
    got, made = draw(kept, files)
    assert made == ["b"] and got["b"] != first["b"] and got["a"] == first["a"]


def test_another_size_or_code_draws_all(kept, files, monkeypatch):
    draw(kept, files)
    assert len(draw(kept, files, ("cutout", 256))[1]) == 3
    draw(kept, files)
    monkeypatch.setattr(drawn, "_code", lambda: b"other code")
    assert len(draw(kept, files)[1]) == 3


def test_what_is_not_used_goes(kept, files):
    draw(kept, files)
    (files[0].parent / "d").write_bytes(b"d")
    draw(kept, [files[0], files[0].parent / "d"])
    assert draw(kept, [files[1]])[1] == ["b"]


@pytest.mark.parametrize("harm", [
    lambda b: b[:-1], lambda b: b[:20], lambda b: b"", lambda b: b"HXDRAWN2" + b[8:], lambda b: b + b"x",
    lambda b: b[:8] + b"\xff\xff\xff\xff" + b[12:], lambda b: b[:12] + b"{" + b[13:]])
def test_a_damaged_file_only_costs_time(kept, files, harm):
    first, _ = draw(kept, files)
    blob = open(kept, "rb").read()
    open(kept, "wb").write(harm(blob))
    assert draw(kept, files) == (first, ["a", "b", "c"])
    assert draw(kept, files) == (first, [])


def test_one_damaged_picture_is_drawn_again(kept, files):
    first, _ = draw(kept, files)
    blob = bytearray(open(kept, "rb").read())
    blob[-1] ^= 1
    open(kept, "wb").write(blob)
    assert draw(kept, files) == (first, ["c"])
    assert draw(kept, files) == (first, [])


def test_no_place_to_keep_them(tmp_path, files):
    first, _ = draw(None, files)
    folder = tmp_path / "taken"
    folder.mkdir()
    assert draw(str(folder), files) == (first, ["a", "b", "c"])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a", "b", "c", "taken"]
