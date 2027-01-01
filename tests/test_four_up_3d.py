"""Four Up on the engine: the same rules in both windows, discs that lie where the rules put them, every way of pointing at a
column, the winning four, and the slat that empties the frame."""

import random

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.four_up import art3d, view3d
from arcadium.games.four_up import game as rules
from arcadium.games.four_up import logic as L

from .conftest import close_engine

INFO = by_id("four_up")
SHAPES = [(1280, 360), (640, 360), (480, 360), (360, 360), (202, 360)]          # 32:9, 16:9, 4:3, square, upright


def _app(size=(640, 360)):
    from arcadium.app import App
    from arcadium.core.storage import Storage

    st = Storage(memory=True)
    st.game("four_up")["seen_help"] = True
    a = App(headless=True, audio=False, engine=True, storage=st, window_size=size)
    if a.engine is None:
        pytest.skip("no OpenGL 4.3")
    return a


@pytest.fixture(scope="module")
def engine():
    a = _app()
    yield a
    close_engine(a)


def _fresh(a, mode="2 Players", device="mouse"):
    """A run in the engine window, with the first turn begun."""
    random.seed(4)
    old = a.current_game
    a.launch(INFO, mode, replace=old is not None)
    while a.current_game in (old, None):
        a.step(1)
    a.step(2)
    a.input.last_device = device
    _until(a.current_game, "turn")
    return a.current_game


def _until(g, state: str, most: int = 900) -> None:
    for _ in range(most):
        if g.state == state:
            return
        g.update(1 / 60)
    raise AssertionError((g.state, state))


def _play(g, columns) -> None:
    for c in columns:
        _until(g, "turn")
        assert g._drop(c), c
        _until(g, "drop")
        for _ in range(900):
            g.update(1 / 60)
            if g.state != "drop":
                break


FOUR = [0, 0, 1, 1, 2, 2, 3]          # along the bottom row for the first player


def _send(kind, **kw) -> None:
    pygame.event.post(pygame.event.Event(kind, **kw))


def _key(a, key) -> None:
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        _send(kind, key=key, mod=0, unicode="", scancode=0)
    a.step(2)


def _on_screen(g, p):
    """Where a place in the world is, in UI pixels."""
    cam, (w, h) = g.view.camera(), g.view.ui_size
    q = cam.projection(w / h) @ cam.view() @ np.append(p, 1.0)
    return (q[0] / q[3] * 0.5 + 0.5) * w, (0.5 - q[1] / q[3] * 0.5) * h


def _window(a, g, column, row=2):
    """Where in the window (its own pixels) a hole is."""
    x, y = _on_screen(g, (*art3d.spot(column, row), art3d.GAP + art3d.BOARD))
    k = a.engine.window_size[1] / 1080
    return round(x * k), round(y * k)


def _click(a, pos, touch=False) -> None:
    _send(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=touch)
    a.step(1)
    _send(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=touch)
    a.step(1)


def _resting(g) -> dict:
    return {(d.c, d.r): d.p for d in g.discs}


# ---------------------------------------------------------------- the rules and where things lie
@pytest.mark.parametrize("mode", INFO.modes)
def test_both_windows_play_the_same_game(app, engine, mode):
    columns = [3, 3, 2, 4, 4, 1, 5]
    games = []
    for g in (rules.FourUp(app, INFO, mode), _fresh(engine, mode)):
        random.seed(2)
        g._turn_update = lambda dt: None          # (the CPU keeps its hands off)
        _play(g, columns)
        games.append(g)
    flat, deep = games
    assert flat.view is None and deep.view is not None
    assert flat.board.cells == deep.board.cells and flat.total_discs == deep.total_discs == len(columns)
    assert deep.view.hour.name == {"Vs CPU": "Morning", "Vs CPU Hard": "Firing night", "2 Players": "Evening"}[mode]


def test_a_disc_comes_to_lie_where_the_rules_put_it(engine):
    g = _fresh(engine)
    _play(g, [3, 3, 3, 0])
    for _ in range(60):
        g.update(1 / 60)
    shown = view3d.pieces(g)[:len(g.discs)]
    for d, (p, x, y, z, *_) in zip(g.discs, shown, strict=True):
        assert p == d.p == g.board.cells[d.c][d.r] and z == 0.0
        assert (x, y) == pytest.approx(art3d.spot(d.c, d.r))


def test_a_disc_settles_once_and_never_bounces_high(engine):
    g = _fresh(engine)
    g._drop(6)
    d, heights = g.discs[-1], []
    while not d.settled:
        g._update_discs(1 / 240)
        if d.landed:
            heights.append(view3d.height(d.y) - art3d.spot(d.c, d.r)[1])
    assert 0.002 < max(heights) < 0.012 and d.bounces == 2


def test_the_ghost_and_the_waiting_disc_follow_the_column(engine):
    g = _fresh(engine)
    g.sel = 5
    for _ in range(60):
        g.update(1 / 60)
    player, x, y, *_ = view3d.pieces(g)[-1]
    assert player == g.board.to_move and x == pytest.approx(art3d.spot(5, 0)[0], abs=1e-3) and y > art3d.TOP + art3d.DISC


# ---------------------------------------------------------------- pointing at it
@pytest.mark.parametrize("size", SHAPES)
def test_the_pointer_finds_the_column_you_see_in_every_window(engine, size):
    g = _fresh(engine)
    view = g.view
    view.ui_size = (size[0] * 3, size[1] * 3)
    for c in range(L.W):
        for r in (0, L.H - 1, L.H + 0.5):                       # the lowest hole, the highest and where the disc waits
            for dx in (-0.4, 0.0, 0.4):
                assert view.column_at(_on_screen(g, (*art3d.spot(c + dx, r), 0.01))) == c, (c, r, dx)
    assert view.column_at(_on_screen(g, (*art3d.spot(-1, 2), 0.0))) is None
    assert view.column_at(_on_screen(g, (*art3d.spot(L.W, 2), 0.0))) is None
    assert view.column_at(_on_screen(g, (0.0, 0.0, 0.5))) is None          # (the table)


@pytest.mark.parametrize("size", SHAPES)
def test_the_frame_the_piles_and_the_rounds_won_are_in_every_window(engine, size):
    g = _fresh(engine)
    view = g.view
    w, h = view.ui_size = (size[0] * 3, size[1] * 3)
    corners = [(s * (art3d.HALF_W + 0.04), y, 0.0) for s in (-1, 1) for y in (0.0, art3d.TOP + 0.03)]
    if view.narrow:
        corners += [(s * (art3d.ASIDE + 0.16), y, z) for s in (-1, 1) for y, z in ((0.22, art3d.FRONT), (0.0, art3d.FRONT + 0.15))]
    else:
        corners += [(s * (art3d.PILES + 0.08), y, z) for s in (-1, 1) for y, z in ((0.22, 0.0), (0.0, 0.33))]
    for p in corners:
        x, y = _on_screen(g, p)
        assert 0 <= x <= w and 0 <= y <= h, (p, x, y)


@pytest.mark.parametrize("touch", [False, True])
def test_a_mouse_and_a_finger_drop_into_the_column_they_let_go_of(engine, touch):
    g = _fresh(engine, device="touch" if touch else "mouse")
    _click(engine, _window(engine, g, 5), touch=touch)
    assert _resting(g) == {(5, 0): 0}


def test_arrows_space_numbers_and_a_gamepad_drop_too(engine):
    g = _fresh(engine, device="keyboard")
    _key(engine, pygame.K_RIGHT)
    _key(engine, pygame.K_SPACE)
    assert _resting(g) == {(4, 0): 0}
    _until(g, "turn")
    _key(engine, pygame.K_1)
    assert _resting(g)[0, 0] == 1
    _until(g, "turn")
    for button in (pygame.CONTROLLER_BUTTON_DPAD_LEFT, pygame.CONTROLLER_BUTTON_A):
        for kind in (pygame.CONTROLLERBUTTONDOWN, pygame.CONTROLLERBUTTONUP):
            _send(kind, button=button, instance_id=0)
        engine.step(2)
    assert len(g.discs) == 3 and g.discs[-1].c < 4


def test_a_finger_can_pause(engine, monkeypatch):
    g = _fresh(engine, device="touch")
    paused = []
    monkeypatch.setattr(engine, "auto_pause", lambda *q: paused.append(1))
    x, y, w, h = g.view.button()
    k = engine.engine.window_size[1] / 1080
    _click(engine, (round((x + w / 2) * k), round((y + h / 2) * k)), touch=True)
    assert paused and not g.discs


# ---------------------------------------------------------------- the end of a round
def test_the_four_stands_out_without_colour_and_the_rest_steps_back(engine):
    g = _fresh(engine)
    _play(g, FOUR)
    for _ in range(40):
        g.update(1 / 60)
    assert g.state == "round_end" and sorted(g.line) == [(c, 0) for c in range(4)]
    lit = {(d.c, d.r): piece[5] for d, piece in zip(g.discs, view3d.pieces(g), strict=True)}
    assert all(v == 1.0 if cell in g.line else v < 0.4 for cell, v in lit.items())
    place = g.view.kit.place
    laid = []
    real = place.four
    place.four = lambda r, line, shown: laid.append((line, shown)) or real(r, line, shown)
    try:
        engine.step(1)
    finally:
        del place.four
    assert laid and sorted(laid[0][0]) == sorted(g.line) and min(laid[0][1]) == 1.0


def test_the_slat_is_pulled_and_the_next_round_begins_with_an_empty_frame(engine):
    g = _fresh(engine)
    _play(g, FOUR)
    _until(g, "clear")
    assert view3d.pulled(g) == 0.0 and len(view3d.pieces(g)) == len(FOUR)
    heights = []
    for _ in range(30):
        g.update(1 / 60)
        heights.append(sum(p[2] for p in view3d.pieces(g)))
    assert view3d.pulled(g) == 1.0 and heights == sorted(heights, reverse=True) and len(view3d.pieces(g)) < len(FOUR) + 1
    for _ in range(20):
        g.update(1 / 60)
    assert g.state == "clear" and len(view3d.pieces(g)) == 0, "all of it is in the box before the next round"
    _until(g, "serve")
    assert g.round == 2 and not g.discs and g.wins == [1, 0]
    for _ in range(30):
        g.update(1 / 60)
    assert view3d.pulled(g) == 0.0


def test_the_end_of_a_round_can_be_skipped(engine):
    g = _fresh(engine, device="keyboard")
    _play(g, FOUR)
    for _ in range(60):
        g.update(1 / 60)
    _key(engine, pygame.K_SPACE)
    assert g.state == "clear"
    _key(engine, pygame.K_SPACE)
    assert g.state == "serve" and g.round == 2 and not g.discs


def test_reduced_motion_is_short_and_calm(engine):
    engine.settings["reduced_motion"] = True
    try:
        g = _fresh(engine)
        _play(g, FOUR)
        _until(g, "clear")
        g.update(0.35)
        left = view3d.pieces(g)
        assert len(left) == len(FOUR) and len({round(p[2] - art3d.spot(0, d.r)[1], 4) for d, p in zip(g.discs, left, strict=True)}) == 1     # all together
        assert max(abs(p[4]) for p in left) <= 0.06                     # and none of them turns
        n = 0
        while g.state == "clear":
            g.update(1 / 60)
            n += 1
        assert n / 60 + 0.35 <= rules.CLEAR_CALM + 0.05 < rules.CLEAR_TIME
    finally:
        engine.settings["reduced_motion"] = False


def test_the_board_of_the_last_round_stays_up_behind_the_results(engine):
    g = _fresh(engine)
    g.wins, g.round = [2, 0], 3
    _play(g, FOUR)
    for _ in range(600):
        g.update(1 / 60)
        if g.over:
            break
    assert g.over and g.state == "match_end" and len(view3d.pieces(g)) == len(FOUR)
    engine.step(90)
    assert engine.stack[-1] is not g and g in engine.stack          # the results, over the bench


def test_the_classic_window_has_no_slat_to_wait_for(app):
    random.seed(1)
    g = rules.FourUp(app, INFO, "2 Players")
    _play(g, FOUR)
    seen = set()
    for _ in range(300):
        g.update(1 / 60)
        seen.add(g.state)
    assert "clear" not in seen and g.round == 2


# ---------------------------------------------------------------- the place
def test_nothing_begins_before_the_place_is_made(engine):
    g = _fresh(engine)
    g.view.loaded = False
    before = g.state, g.state_t, g.play_time
    g.update(0.5)
    assert (g.state, g.state_t) == before[:2] and g.play_time == 0.0
    g.view.loaded = True


def test_closing_lets_go_of_everything():
    a = _app()
    g = _fresh(a)
    a.step(2)
    shared = g.view.kit
    made = list(shared.place.made)
    shared.release()
    assert all(m.vbo is None for m in made if hasattr(m, "vbo")) and not shared.skies
    a.engine._shared.pop("four_up.kit")
    close_engine(a)
