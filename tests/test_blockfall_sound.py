"""Blockfall's sounds: a set of its own, and one for each thing that happens."""

import pytest

pytest.importorskip("numpy")

from arcadium.games.base import by_id  # noqa: E402
from arcadium.games.blockfall import logic as L  # noqa: E402


@pytest.fixture
def heard(app, monkeypatch):
    names = []
    monkeypatch.setattr(app.audio, "play", lambda name, *a, **k: names.append(name))
    app.storage.game("blockfall")["seen_help"] = True
    app.launch(by_id("blockfall"), "Marathon")
    app.current_game.started = True
    names.clear()
    return app.current_game, names


def _fill(g, rows, gap=None):
    for y in range(L.ROWS - rows, L.ROWS):
        g.grid[y] = [0 if x == gap else 1 for x in range(L.COLS)]


def test_a_held_key_is_heard_once(heard):
    g, names = heard
    assert g._shift(1) and g._shift(1, heard=False)
    assert names == ["bf_move"]


def test_a_drop_is_one_sound_and_a_clear_takes_its_place(heard):
    g, names = heard
    g._hard_drop()
    assert names == ["bf_drop"]
    for rows, name in ((1, "bf_clear"), (4, "bf_quad")):
        names.clear()
        g.grid[:] = L.new_grid()
        _fill(g, rows, gap=0)
        p = g.piece = L.Piece("I")
        p.rot = 1
        while L.try_move(g.grid, p, -1, 0):
            pass
        g._refresh_ghost()
        g._hard_drop()
        assert [n for n in names if n.startswith("bf_")] == [name]
        g._finish_clear()


def test_a_level_is_heard_after_the_lines(heard):
    g, names = heard
    g.lines = 9
    _fill(g, 2)
    g._start_clear([L.ROWS - 1], None)
    assert "bf_level" not in names
    g._finish_clear()
    assert names[-1] == "bf_level"


def test_the_band_fills_up_with_the_stack(heard):
    g, _names = heard
    g._spawn()
    assert g.audio.intensity == 0.0
    _fill(g, 15, gap=0)
    g._spawn()
    assert g.audio.intensity == 1.0
