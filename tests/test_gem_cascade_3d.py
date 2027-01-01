"""Gem Cascade on the engine: the same game in both windows, every way of swapping two stones, and a run from its first swap to its end."""

import random

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.gem_cascade import art3d, hud3d, view3d
from arcadium.games.gem_cascade import board as B
from arcadium.games.gem_cascade import game as rules
from arcadium.shell import kit

from .conftest import close_engine

INFO = by_id("gem_cascade")


def _engine(size=(640, 360), mode="Timed", seed=4, device="mouse", **settings):
    from arcadium.app import App
    from arcadium.core.storage import Storage

    st = Storage(memory=True)
    st.game("gem_cascade")["seen_help"] = True
    a = App(headless=True, audio=False, engine=True, storage=st, window_size=size)
    if a.engine is None:
        pytest.skip("no OpenGL 4.3")
    for k, v in settings.items():
        a.settings[k] = v
    a.input.last_device = device
    random.seed(seed)
    a.launch(INFO, mode)
    a.step(2)
    return a, a.current_game


@pytest.fixture(scope="module")
def played():
    a, g = _engine()
    yield a, g
    close_engine(a)


def _fresh(a, mode="Timed", seed=4, device="mouse"):
    random.seed(seed)
    old = a.current_game
    a.launch(INFO, mode, replace=old is not None)
    while a.current_game in (old, None):
        a.step(1)
    a.input.last_device = device
    _still(a.current_game)
    return a.current_game


def _still(g, most: int = 4000) -> None:
    for _ in range(most):
        if g.phase in ("idle", "end"):
            return
        g.update(1 / 60)
    raise AssertionError(g.phase)


def _kinds(g) -> list:
    return [(p.kind, p.special) for row in g.grid for p in row]


def _send(kind, **kw) -> None:
    pygame.event.post(pygame.event.Event(kind, **kw))


def _key(key) -> None:
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        _send(kind, key=key, mod=0, unicode="", scancode=0)


def _spot(a, g, cell, shift=(0.0, 0.0)):
    """Where in the window a cell is, in its own pixels."""
    x, y = g.view.project(art3d.wall(*art3d.cell(cell[1] + shift[0], cell[0] + shift[1]), 0.05))
    k = a.engine.window_size[1] / 1080
    return round(x * k), round(y * k)


# ---------------------------------------------------------------- the rules
@pytest.mark.parametrize("mode", INFO.modes)
def test_both_windows_play_the_same_game(app, played, mode):
    """The same dice and the same swaps: the same stones, points and cascades, whichever window draws them."""
    a, _ = played
    random.seed(9)
    flat = rules.GemCascade(app, INFO, mode)
    random.seed(9)
    deep = rules.GemCascade(a, INFO, mode)
    _still(flat)
    _still(deep)
    assert flat.view is None and deep.view is not None
    for i in range(14):
        assert _kinds(flat) == _kinds(deep) and flat.points == deep.points
        move = flat.moves_cache[(i * 5) % len(flat.moves_cache)]
        for g in (flat, deep):
            assert g._try_swap(*move)
            g.update(1 / 60)
            _still(g)
    assert flat.points == deep.points > 0 and flat.level == deep.level


# ---------------------------------------------------------------- what the playtest found
def _daily(app, hint=False, first=0):
    random.seed(77)
    g = rules.GemCascade(app, INFO, "Moves")
    _still(g)
    boards = []
    for i in range(8):
        if hint and i == 2:
            g.show_hint()
        assert g._try_swap(*g.moves_cache[-1 if i == 0 and first else 0])
        g.update(1 / 60)
        _still(g)
        boards.append(_kinds(g))
    return boards, g


def test_a_hint_does_not_change_the_stones_of_the_day(app):
    assert _daily(app)[0] == _daily(app, hint=True)[0]


def test_every_column_has_its_own_stones_in_store(app):
    """Whoever swaps differently still gets the same stones in the same order in each column."""
    from arcadium.games.gem_cascade import board as B

    def column(empty, c=5):
        grid = [[B.Gem((r + 2 * k) % 6) for k in range(8)] for r in range(8)]
        for k in empty:
            grid[0][k] = grid[1][k] = None
        B.collapse(grid, [random.Random(k) for k in range(8)])
        return [grid[r][c].kind for r in range(2)]
    assert column((5,)) == column((0, 1, 2, 5)) == column(range(8))


def test_time_won_with_the_last_stones_is_played(app):
    random.seed(4)
    g = rules.GemCascade(app, INFO, "Timed")
    _still(g)
    g.points, g.time_left = rules.goal(1) - 10, 0.05
    assert g._try_swap(*g.moves_cache[0])
    _still(g)
    assert g.level == 2 and g.phase == "idle" and not g.timeup and 0 < g.time_left < 6
    g.time_left = 0.01
    for _ in range(5):
        g.update(1 / 60)
    assert g.over


def _dealt(a, mode, seed):
    """A game with a board and stones to come that are the same each time (a launch throws new dice)."""
    from arcadium.games.gem_cascade import board as B

    g, dice = _fresh(a, mode), random.Random(seed)
    for row, kinds in zip(g.grid, B.random_board(dice), strict=True):
        for p, q in zip(row, kinds, strict=True):
            p.kind = q.kind
    g.columns = [random.Random(dice.getrandbits(32)) for _ in range(B.N)]
    g.moves_cache = B.find_moves(g.grid)
    return g


def _ahead(a, mode="Moves"):
    """A game whose stones still move, and a swap that will be there when they rest, with a stone that lies still already."""
    for seed in range(4, 30):
        g = _dealt(a, mode, seed)
        g._try_swap(*g.moves_cache[0])
        while g.phase != "fall":
            g.update(1 / 60)
        still = {(r, c): p for r, row in enumerate(g.grid) for c, p in enumerate(row) if p.mv is None}
        _still(g)
        moves = [m for m in g.moves_cache if still.get(m[0]) is g.grid[m[0][0]][m[0][1]]]
        if g.turns[0][2] == 1 and moves:
            g = _dealt(a, mode, seed)                         # the same dice: it comes out the same
            g._try_swap(*g.moves_cache[0])
            while g.phase != "fall":
                g.update(1 / 60)
            return g, moves[0]
    raise AssertionError("no such board")


@pytest.mark.parametrize("held", [True, False, "until they rest"])
def test_a_hand_ahead_of_the_stones_is_not_lost(played, held):
    a, _ = played
    g, move = _ahead(a)
    _send(pygame.MOUSEBUTTONDOWN, pos=_spot(a, g, move[0]), button=1, touch=False)
    a.step(1)
    _send(pygame.MOUSEMOTION, pos=_spot(a, g, move[1]), rel=(9, 9), buttons=(1, 0, 0), touch=False)
    a.step(1)
    assert g.early is not None and len(g.turns) == 1
    if not held:
        _send(pygame.MOUSEBUTTONUP, pos=_spot(a, g, move[1]), button=1, touch=False)
        a.step(1)
    _still(g)
    if held == "until they rest":
        _send(pygame.MOUSEBUTTONUP, pos=_spot(a, g, move[1]), button=1, touch=False)
    a.step(2)
    assert _swapped(g, move) and g.early is None
    _send(pygame.MOUSEBUTTONUP, pos=_spot(a, g, move[1]), button=1, touch=False)
    a.step(1)


@pytest.mark.parametrize("why", ["another stone", "long ago"])
def test_an_early_hand_never_swaps_what_it_did_not_touch(played, why):
    a, _ = played
    g, move = _ahead(a)
    g.early = [move[0], object() if why == "another stone" else g.grid[move[0][0]][move[0][1]], (move[0][1] + .5, move[0][0] + .5), (move[1][1] + .5, move[1][0] + .5), 0.0 if why == "another stone" else 1.0]
    _still(g)
    a.step(2)
    assert g.phase == "idle" and g.early is None and g.selected is None and g.moves_left == rules.MOVES_START - 1


def test_the_cursor_and_the_buttons_answer_while_stones_move(played, monkeypatch):
    a, _ = played
    g, _move = _ahead(a, "Zen")
    g.cursor = (3, 3)
    _key(pygame.K_RIGHT)
    a.step(1)
    assert g.cursor == (3, 4) and g.phase == "fall"
    _click(a, g, "finish")
    _still(g)
    a.step(1)
    assert g.phase == "end"
    g = _fresh(a, "Timed", device="touch")
    g._try_swap(*g.moves_cache[0])
    paused = []
    monkeypatch.setattr(a, "auto_pause", lambda *q: paused.append(1))
    _click(a, g, "pause", touch=True)
    assert paused and g.phase != "idle"


def test_the_made_up_players_play_the_same_run_twice(app):
    from tools import gem_cascade_playtest as made_up

    runs = [made_up.play(app, "Moves", made_up.PLAYERS["average"], 3, 900) for _ in range(2)]
    assert runs[0] == runs[1] and runs[0].swaps >= rules.MOVES_START and runs[0].points > 0


# ---------------------------------------------------------------- pointing at it
@pytest.mark.parametrize("size", [(1280, 360), (640, 360), (480, 360), (360, 360), (202, 360)])
def test_the_pointer_finds_every_cell_in_every_window(size):
    cam = art3d.camera(size[0] / size[1])
    see = cam.projection(size[0] / size[1]) @ cam.view()
    for r in range(B.N):
        for c in range(B.N):
            for dx, dy in ((0, 0), (0.42, 0.42), (-0.42, -0.42)):
                q = see @ np.append(art3d.wall(*art3d.cell(c + dx, r + dy), 0.05), 1.0)
                at = (q[0] / q[3] * 0.5 + 0.5) * size[0], (0.5 - q[1] / q[3] * 0.5) * size[1]
                u, v = view3d.cell_under(cam, size, at)
                assert (u, v) == pytest.approx((c + dx + 0.5, r + dy + 0.5), abs=1e-3)


def _swapped(g, move) -> bool:
    return g.swap_info is not None and {g.swap_info[0], g.swap_info[1]} == set(move)


def test_drag_a_stone(played):
    a, _ = played
    g = _fresh(a)
    move = g.moves_cache[0]
    _send(pygame.MOUSEBUTTONDOWN, pos=_spot(a, g, move[0]), button=1, touch=False)
    a.step(2)
    assert g.selected == move[0]
    _send(pygame.MOUSEMOTION, pos=_spot(a, g, move[1]), rel=(9, 9), buttons=(1, 0, 0), touch=False)
    a.step(2)
    _send(pygame.MOUSEBUTTONUP, pos=_spot(a, g, move[1]), button=1, touch=False)
    a.step(2)
    assert _swapped(g, move)


def test_click_one_and_then_its_neighbour(played):
    a, _ = played
    g = _fresh(a)
    move = g.moves_cache[-1]
    for cell in move:
        assert not _swapped(g, move)
        _send(pygame.MOUSEBUTTONDOWN, pos=_spot(a, g, cell), button=1, touch=False)
        a.step(1)
        _send(pygame.MOUSEBUTTONUP, pos=_spot(a, g, cell), button=1, touch=False)
        a.step(2)
    assert _swapped(g, move)


def test_the_keyboard_swaps(played):
    a, _ = played
    g = _fresh(a, device="keyboard")
    (r0, c0), (r1, c1) = move = g.moves_cache[0]
    g.cursor = r0, c0
    _key(pygame.K_RETURN)
    a.step(2)
    assert g.selected == (r0, c0)
    _key({(0, 1): pygame.K_RIGHT, (0, -1): pygame.K_LEFT, (1, 0): pygame.K_DOWN, (-1, 0): pygame.K_UP}[r1 - r0, c1 - c0])
    a.step(2)
    assert _swapped(g, move)


def _click(a, g, name, touch=False) -> None:
    x, y, w, h = g.view.hud.buttons()[name]
    k = a.engine.window_size[1] / 1080
    at = round((x + w / 2) * k), round((y + h / 2) * k)
    _send(pygame.MOUSEBUTTONDOWN, pos=at, button=1, touch=touch)
    a.step(1)
    _send(pygame.MOUSEBUTTONUP, pos=at, button=1, touch=touch)
    a.step(1)


def test_the_buttons_work(played):
    a, _ = played
    g = _fresh(a, "Zen")
    _click(a, g, "hint")
    assert g.hint in g.moves_cache
    assert g.phase == "idle" and "pause" not in g.view.hud.buttons()
    _click(a, g, "finish")
    assert g.phase == "end" and g.over
    assert "finish" not in _fresh(a, "Timed").view.hud.buttons()


@pytest.mark.parametrize("size", [(2560, 1080), (1920, 1080), (1440, 1080), (1080, 1080), (608, 1080)])
def test_buttons_stay_off_the_board(played, size):
    a, _ = played
    view = _fresh(a, "Zen", device="touch").view
    view.ui_size = size
    left, top = view.project(art3d.wall(-art3d.HALF, 2 * art3d.HALF))
    right, foot = view.project(art3d.wall(art3d.HALF, 0.0))
    assert {"hint", "finish", "pause"} == set(view.hud.buttons())
    for x, y, w, h in view.hud.buttons().values():
        assert x >= 0 and x + w <= size[0] and y + h <= size[1]
        assert x + w < left or x > right or y > foot or y + h < top


# ---------------------------------------------------------------- what is seen
def test_a_refused_swap_and_a_hint_are_seen(played):
    a, _ = played
    g = _fresh(a)
    legal = {frozenset(m) for m in g.moves_cache}
    bad = next(((r, c), (r, c + 1)) for r in range(8) for c in range(7) if frozenset(((r, c), (r, c + 1))) not in legal)
    before = _kinds(g)
    g._try_swap(*bad)
    turned = 0.0
    for _ in range(60):
        g.update(1 / 60)
        turned = max(turned, max(abs(p[8]) for p in view3d.pieces(g, g.time)))
    assert turned > 0.05 and _kinds(g) == before
    still = [p[2:4] for p in view3d.pieces(g, 0.6)]
    g.show_hint()
    moved = [p[2:4] for p in view3d.pieces(g, 0.6)]
    assert sum(x != y for x, y in zip(still, moved, strict=True)) == 2


def test_reduced_motion_keeps_still_but_still_hints(played):
    a, _ = played
    g = _fresh(a)
    a.settings["reduced_motion"] = True
    try:
        assert g.view.camera() == g.view.camera(still=True)
        plain = view3d.pieces(g, 0.6)
        g.show_hint()
        hinted = view3d.pieces(g, 0.6)
        assert [p[2:4] for p in plain] == [p[2:4] for p in hinted]
        assert sum(p[7] != q[7] for p, q in zip(plain, hinted, strict=True)) == 2
    finally:
        a.settings["reduced_motion"] = False


def test_the_columns_show_the_level_and_what_is_left(played):
    a, _ = played
    g = _fresh(a)
    g.shown = g.points = 500
    g.time_left = 45.0
    assert view3d.levels(g) == pytest.approx((0.5, 0.5))
    g.level, g.shown = 2, 1000
    assert view3d.levels(g)[0] == 0.0
    g.time_left = 300.0
    assert view3d.levels(g)[1] == 1.0
    assert view3d.levels(_fresh(a, "Zen"))[1] == 0.0


def test_time_running_out_is_said_early(played):
    a, _ = played
    g = _fresh(a)
    assert g.view.hud.low == 0.0
    g.started = True
    seen = []
    for g.time_left in (30.0, 9.0, 4.0, 1.0):
        seen.append(g.view.hud.low)
    assert seen[0] == 0.0 and seen == sorted(seen) and 0 < seen[1] < seen[3] == 1.0
    assert hud3d.invitation("touch")[0] != hud3d.invitation("keyboard")[0]


@pytest.mark.parametrize("power", [B.LINE_H, B.LINE_V, B.BOMB, B.PRISM])
def test_every_power_goes_off_in_the_picture(played, power):
    a, _ = played
    g = _fresh(a, "Zen")
    p = g.grid[4][4]
    p.special = power
    if power == B.PRISM:
        p.kind = B.PRISM_KIND
    else:                                           # three of its kind in a row, once the one above comes down
        for r, c in ((4, 3), (3, 5)):
            g.grid[r][c].kind, g.grid[r][c].special = p.kind, B.PLAIN
    a.step(2)
    assert g._try_swap(*(((4, 4), (4, 5)) if power == B.PRISM else ((3, 5), (4, 5))))
    seen = 0
    for _ in range(90):
        a.step(1)
        seen += bool(g.beams or g.bolts or g.view.water.rings)
    assert seen > 10 and g.points > 100


# ---------------------------------------------------------------- a whole run
@pytest.mark.parametrize("mode", ["Timed", "Moves"])
def test_a_run_from_its_first_swap_to_the_results(played, mode):
    a, _ = played
    g = _fresh(a, mode)
    if mode == "Timed":
        g.time_left = 2.0
    else:
        g.moves_left = 2
    for _ in range(3000):
        if g.over:
            break
        if g.phase == "idle" and g.moves_cache and not g.timeup:
            g._try_swap(*g.moves_cache[0])
        g.update(1 / 60)
    assert g.over and g.points > 0
    a.step(90)
    assert a.top is g                               # the panel over the wall tells the run first
    a.step(14 * 60)
    assert a.top is not g                           # and the results come by themselves


def _lab(c) -> np.ndarray:
    c = np.asarray(c) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    xyz = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]]) @ c / (0.9505, 1.0, 1.089)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.array([116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])])

# ---------------------------------------------------------------- what the interface tells
def _play(g, seconds: float) -> None:
    """Swap whatever goes, as fast as the stones settle."""
    for _ in range(round(seconds * 60)):
        if g.over:
            return
        if g.phase == "idle" and g.moves_cache:
            g._try_swap(*g.moves_cache[0])
        g.update(1 / 60)


def test_the_story_of_a_run_adds_up_to_its_score(played):
    a, _ = played
    g = _fresh(a, "Zen")
    _play(g, 12)
    assert len(g.turns) > 5
    assert sum(t[0] for t in g.turns) == g.points
    assert 0 < sum(sum(t[1]) for t in g.turns) <= g.cleared
    rows = hud3d.bars(g.turns, 4)
    assert len(rows) <= 4 and sum(r[0] for r in rows) == g.points
    assert max((r[2] for r in rows), default=0) == (g.level if g.level > 1 else 0)


def test_a_gold_stone_is_explained_twice_and_then_no_more(played):
    a, _ = played
    g = _fresh(a, "Zen")
    g.data.pop("taught", None)
    for told in (True, True, False):
        g.lesson = None
        g._teach(B.LINE_V, g.grid[3][3])
        assert (g.lesson is not None) == told
    g._teach(B.BOMB, g.grid[3][3])                  # another sort is news again
    a.step(2)
    for _ in range(round(rules.LESSON * 60) + 2):
        g.update(1 / 60)
    assert g.lesson is None
    assert len({hud3d.lesson(k) for k in (B.LINE_H, B.LINE_V, B.BOMB, B.PRISM)}) == 4


def _over(a, device="mouse", mode="Zen"):
    g = _fresh(a, mode, device=device)
    _play(g, 3)
    _still(g)
    g._finish("Session complete")
    return g


def test_the_end_waits_a_moment_then_plays_again(played):
    a, _ = played
    g = _over(a, "keyboard")
    _key(pygame.K_SPACE)
    a.step(3)
    assert a.current_game is g                      # still swapping: that press was not meant for the panel
    a.step(60)
    _key(pygame.K_SPACE)
    a.step(3)
    assert a.current_game is not g and not a.current_game.over


@pytest.mark.parametrize("way", ["again", "results", "enter"])
def test_the_panel_leads_on(played, way):
    a, _ = played
    g = _over(a)
    a.step(65)
    if way == "enter":
        _key(pygame.K_RETURN)
        a.step(3)
    else:
        _click(a, g, way)
        a.step(2)
    if way == "again":
        assert a.current_game is not g
    else:
        assert type(a.top).__name__ == "ResultsSheet"
        a.pop()
        a.step(30)


@pytest.mark.parametrize("size", [(2560, 1080), (1920, 1080), (1440, 1080), (1080, 1080), (608, 1080)])
def test_the_panel_fits_every_window(played, size):
    a, _ = played
    g = _over(a, "touch")
    hud = g.view.hud
    g.view.ui_size = size
    x, y, w, h = hud.panel()
    assert x >= 0 and y >= 0 and x + w <= size[0]
    assert set(hud.buttons()) == {"again", "results"}
    for bx, by, bw, bh in hud.buttons().values():
        assert bx >= 0 and bx + bw <= size[0] and y + h < by and by + bh <= size[1]
    assert g.toast_low == 40.0 or g.toast_low >= size[1] - y


def _tips() -> set:
    class Run:
        points, specials_made, fired, best_combo = 1000, 0, 0, 1

    run = Run()
    assert hud3d.ending(run, None)[0] is None and hud3d.ending(run, 5000)[0] is None
    assert hud3d.ending(run, 1050)[0] == "So close" and hud3d.ending(run, 900)[0] == "New best"
    tips = {hud3d.ending(run, None)[1]}
    for run.specials_made, run.fired, run.best_combo in ((1, 0, 1), (6, 1, 5), (6, 6, 2), (6, 6, 6)):
        tips.add(hud3d.ending(run, None)[1])
    return tips


def test_the_end_says_how_it_went():
    assert len(_tips()) == 5


def test_no_words_are_cut_short(played):
    a, _ = played
    c = a.engine.gfx.begin_ui(hud3d.FONT)
    for tip in (*_tips(), "You set off 12 of your 28 gold stones. Match them to use them."):
        assert " ".join(kit.wrap(c, tip, hud3d.TOLD, 22, "medium", 2)) == tip
    for rule in hud3d.RULES.values():
        assert c.measure(rule, 24, "semibold") <= hud3d.ROOM
    c.end()


# (from here on tests open windows of their own, which leaves the shared one unusable)
@pytest.mark.parametrize("size,mode", [((1280, 540), "Zen"), ((540, 540), "Moves"), ((304, 540), "Timed"), ((960, 540), "Timed")])
def test_six_kinds_are_six_colours_in_every_window_and_light(size, mode):
    a, g = _engine(size, mode)
    _still(g)
    a.step(2)
    img = np.frombuffer(a.engine.window.read(), np.uint8).reshape(size[1], size[0], 3).astype(float)
    n = max(2, round(art3d.GEM * 0.55 * (_spot(a, g, (0, 1))[0] - _spot(a, g, (0, 0))[0]) / art3d.CELL))
    seen = {}
    for r in range(B.N):
        for c in range(B.N):
            x, y = _spot(a, g, (r, c))
            seen.setdefault(g.grid[r][c].kind, []).append(img[y - n:y + n + 1, x - n:x + n + 1].reshape(-1, 3).mean(0))
    tones = {k: _lab(np.mean(v, 0)) for k, v in seen.items()}
    assert len(tones) == B.KINDS
    assert min(np.linalg.norm(tones[p] - tones[q]) for p in tones for q in tones if p < q) > 18
    close_engine(a)


def test_the_place_is_made_beside_the_window():
    """With a thread, the first frames show the loading screen and the game waits; then it begins from its beginning."""
    from arcadium.engine.ahead import Ahead

    a, g = _engine()
    kit = view3d.Kit(a.engine)
    kit.ahead = Ahead(threaded=True)
    kit.ahead.ask("fountain", lambda: art3d.Fountain(kit.ctx))
    kit.want("night")
    view = g.view
    view.kit, view.hour, view.loaded = kit, art3d.HOURS["night"], False
    waited, was = 0, g.pt
    while not view.loaded and waited < 5000:
        a.step(1)
        waited += 1
        if not view.loaded:
            assert g.pt == was and g.play_time == 0.0
        pygame.time.wait(4)
    assert view.loaded and waited > 1
    a.step(3)
    assert g.pt > was
    kit.release()
    close_engine(a)


# ---------------------------------------------------------------------------- Feel
def _listen(g, monkeypatch):
    """What the game asks to have played, and what the hands feel."""
    heard, felt = [], []
    monkeypatch.setattr(g, "unlock", lambda *_: None)                # a trophy has a sound of its own
    monkeypatch.setattr(g.app.audio, "play", lambda name, *a, **kw: heard.append((name, kw)))
    monkeypatch.setattr(g.input, "rumble", lambda *a: felt.append(a))
    return heard, felt


def test_the_place_is_heard_and_no_instruments(app):
    g = rules.GemCascade(app, INFO, "Zen")
    assert INFO.music is None
    g.enter()
    assert app.audio.instead["win"] == "gc_best" and app.audio.instead["lose"] is None
    g.exit()
    assert not app.audio.instead


def test_playing_again_keeps_the_games_own_sounds(played):
    a, _ = played
    _fresh(a), _fresh(a)
    assert a.audio.instead == rules.sound.INSTEAD


def test_a_swap_is_heard_and_felt_from_the_hand_to_the_landing(app, monkeypatch):
    g = rules.GemCascade(app, INFO, "Zen")
    _still(g)
    heard, felt = _listen(g, monkeypatch)
    assert g._try_swap(*g.moves_cache[0])
    _still(g)
    names = [n for n, _ in heard]
    assert names[:2] == ["gc_swap", "gc_match"] and "gc_land" in names and felt
    assert all(n.startswith("gc_") for n in names)
    pitches = [kw["pitch"] for n, kw in heard if n == "gc_match"]
    assert pitches[0] == 1.0 and pitches == sorted(set(pitches))     # every step of a cascade is higher


def test_a_refused_swap_is_heard_and_felt_and_undone(app, monkeypatch):
    g = rules.GemCascade(app, INFO, "Zen")
    _still(g)
    heard, felt = _listen(g, monkeypatch)
    legal, before = {frozenset(m) for m in g.moves_cache}, _kinds(g)
    bad = next(m for r in range(B.N) for c in range(B.N - 1) if frozenset(m := ((r, c), (r, c + 1))) not in legal)
    assert g._try_swap(*bad)
    _still(g)
    assert [n for n, _ in heard] == ["gc_swap", "gc_bad"] and len(felt) == 1 and _kinds(g) == before


@pytest.mark.parametrize("power,name", [(B.LINE_H, "gc_jet"), (B.LINE_V, "gc_jet"), (B.BOMB, "gc_bomb"), (B.PRISM, "gc_prism")])
def test_every_power_has_a_sound_and_the_bomb_is_felt_most(app, monkeypatch, power, name):
    g = rules.GemCascade(app, INFO, "Zen")
    _still(g)
    heard, felt = _listen(g, monkeypatch)
    g._fire_event(power, (4, 4))
    assert [n for n, _ in heard] == [name] and len(felt) == 1
    g.feel("match")                                                  # something lighter does not cut it short
    assert len(felt) == 1
    assert max(rules.RUMBLE.values(), key=lambda q: q[0])[3] == rules.RUMBLE["bomb"][3] == max(q[3] for q in rules.RUMBLE.values())


def test_the_cursor_and_the_hint_are_silent(played, monkeypatch):
    a, _ = played
    g = _fresh(a)
    heard, _ = _listen(g, monkeypatch)
    for key in (pygame.K_LEFT, pygame.K_UP, pygame.K_h):
        _key(key)
        a.step(2)
    assert g.hint and not heard


def test_the_water_runs_stronger_in_a_cascade_and_falls_back(app, monkeypatch):
    g = rules.GemCascade(app, INFO, "Zen")
    _still(g)
    now = {}
    monkeypatch.setattr(app.audio, "loop", lambda key, make, volume, pan=0.0: now.__setitem__(key, volume))
    rules.sound.place(g)
    rest = now["gc_water"]
    assert set(now) == {"gc_water", rules.sound.AIR["Zen"][0]}
    g.flow = 1.0
    rules.sound.place(g)
    assert now["gc_water"] > 1.5 * rest
    for _ in range(600):
        g.update(1 / 60)
    assert now["gc_water"] < 1.02 * rest
    g.phase = "end"
    rules.sound.place(g)
    assert now["gc_water"] < 0.6 * rest


def _at(g, cell, **kw):
    """Where the stone of a cell is drawn."""
    return view3d.pieces(g, 0.0, **kw)[[(round(p.y), round(p.x)) for row in g.grid for p in row].index(cell)]


def test_the_stone_follows_the_finger_and_goes_back(played):
    a, _ = played
    g = _fresh(a)
    cell = (4, 3)
    rest = _at(g, cell)
    _send(pygame.MOUSEBUTTONDOWN, pos=_spot(a, g, cell), button=1, touch=False)
    a.step(1)
    _send(pygame.MOUSEMOTION, pos=_spot(a, g, cell, (0.25, 0.0)), rel=(9, 0), buttons=(1, 0, 0), touch=False)
    a.step(1)
    assert g.pull[0] == cell and 0.15 < g.pull[1] < 0.35 and g.pull[2] == 0.0
    assert _at(g, cell) != rest
    _send(pygame.MOUSEBUTTONUP, pos=_spot(a, g, cell, (0.25, 0.0)), button=1, touch=False)
    a.step(40)
    assert g.pull is None and g.phase == "idle"


def test_a_bomb_shoves_its_neighbours_unless_motion_is_reduced(played):
    a, _ = played
    g = _fresh(a)
    ring = [[3, 4, 0.12, 2.4, art3d.DIAMOND]]
    still, pushed = view3d.pieces(g, 0.0), view3d.pieces(g, 0.0, ring)
    assert still != pushed
    a.settings["reduced_motion"] = True
    try:
        assert view3d.pieces(g, 0.0) == view3d.pieces(g, 0.0, ring)
    finally:
        a.settings["reduced_motion"] = False
