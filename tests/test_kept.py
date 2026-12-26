"""Pictures kept on disk: the same arrays come back, and a damaged or forbidden store only costs the time."""

import numpy as np
import pytest

from arcadium.engine.kept import folder, kept

calls = []


@kept
def one(size: int = 4, tint=(1, 2)):
    calls.append(size)
    return np.full((size, size, 4), tint[0], np.uint8)


@kept
def two(size: int = 4):
    calls.append(size)
    return np.zeros((size, size), np.float32), np.ones(size, np.uint8)


@pytest.fixture(autouse=True)
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCADIUM_CACHE", str(tmp_path / "kept"))
    calls.clear()


def test_painted_once_and_read_back_the_same():
    first, again = one(6), one(6)
    assert calls == [6] and again.dtype == first.dtype and (again == first).all()
    a, b = two()
    c, d = two()
    assert calls == [6, 4] and c.dtype == a.dtype and (c == a).all() and (d == b).all()


def test_other_arguments_are_another_picture():
    assert one(4, tint=(9, 9)).max() == 9 and one(4).max() == 1


def test_a_damaged_picture_is_painted_again():
    one(5)
    for damage in (b"", b"PK\x03\x04 cut short"):
        for f in folder().iterdir():
            f.write_bytes(damage)
        assert one(5).shape == (5, 5, 4)
    assert calls == [5, 5, 5]


def test_nowhere_to_write(tmp_path, monkeypatch):
    (tmp_path / "file").write_text("")
    monkeypatch.setenv("ARCADIUM_CACHE", str(tmp_path / "file" / "under"))
    assert one(3).shape == (3, 3, 4)
