"""Blockfall in the engine window: the same game as in the classic one, to the last point. A piece is always seen where the rules have
it, or on its way there; an hour changes without a stall and without hiding a piece; and nothing is ever said in front of the field."""

import math
import random
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pygame
import pytest

from arcadium.config import HEIGHT, WIDTH
from arcadium.engine.ahead import Ahead
from arcadium.games.base import by_id
from arcadium.games.blockfall import art3d, effects3d, hud3d, stones3d, story, view3d
from arcadium.games.blockfall import game as bf
from arcadium.games.blockfall import logic as L

from .conftest import close_engine

SIZE = (960, 540)
INFO = by_id("blockfall")
MARATHON, ULTRA = "Marathon", "Ultra"
ALL_KEYS = (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_z, pygame.K_DOWN, pygame.K_c)


@pytest.fixture(scope="module")
def tools():
    path = str(Path(__file__).resolve().parents[1] / "tools")
    sys.path.insert(0, path)
    try:
        import blockfall_shots

        yield blockfall_shots
    finally:
        sys.path.remove(path)


def _key(key, down=True):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN if down else pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))


def _button(pos, down=True):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN if down else pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))


def _finger(kind, fid, across, down):
    pygame.event.post(pygame.event.Event(kind, finger_id=fid, touch_id=1, x=across, y=down, dx=0.0, dy=0.0, pressure=1.0))


def _state(g):
    p = g.piece
    return (g.state, g.score, g.lines, g.level, g.combo, g.b2b, g.hold_kind, tuple(map(tuple, g.grid)), p and (p.kind, p.rot, p.x, p.y), tuple(g.bag.peek(5)),
            round(g.fall_acc, 9), round(g.lock_t, 9))


# ---------------------------------------------------------------- the rules, in both windows
@pytest.mark.parametrize("mode", INFO.modes)
def test_the_classic_window_still_draws_itself(app, mode, tools):
    app.launch(INFO, mode)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False) and g.particles.limit > 0 and g.backdrop is not None
    _deal(g)
    g.started, drops, cleared = True, 0, 0
    surf = pygame.Surface((WIDTH, HEIGHT))
    for i in range(700):
        if g.state == "play" and g.piece is not None and i % 3 == 0 and drops < 60:
            g.piece.rot, g.piece.x = tools.best_place(g.grid, g.piece.kind, False)
            g._refresh_ghost()
            g._hard_drop()
            drops += 1
            assert g.trails, "the way of a dropped piece is drawn by the window itself"
        app.step(1)
        if i % 60 == 0:
            g.draw(surf)
        cleared = max(cleared, g.lines)
    assert drops > 40 and cleared > 4 and not g.over


def test_the_time_for_a_row_is_the_rules_own(app):
    app.launch(INFO, MARATHON)
    g = app.current_game
    for level in (1, 5, 12, 25):
        g.level, slow = level, L.fall_interval(level)
        g.vheld.clear()
        assert g.fall_time() == slow
        g.vheld.add("down")
        assert g.fall_time() == min(slow, max(0.02, slow / bf.SOFT_FACTOR)) <= slow


# ---------------------------------------------------------------- a piece on its way between the rules' places
def _bare(kind="T", x=3, y=6, level=1, grid=None):
    """As much of a game as the view asks about for the piece in hand."""
    g = SimpleNamespace(grid=grid or L.new_grid(), piece=L.Piece(kind, 0, x, y), px_off=0.0, fall_acc=0.0, level=level, lock_t=0.0)
    g._grounded = lambda: L.collides(g.grid, g.piece.kind, g.piece.rot, g.piece.x, g.piece.y + 1)
    g.fall_time = lambda: L.fall_interval(g.level)
    return g


def test_a_piece_sinks_evenly_and_never_into_anything():
    """It is seen between the row the rules have it in and the next one, which is free. On the floor it lies where it is."""
    for level in (1, 6, 14):
        g, hand, rows = _bare(level=level, y=1), view3d.Hand(), []
        floor = L.drop_y(g.grid, g.piece)
        for _ in range(4000):
            g.fall_acc += 1 / 60
            while g.fall_acc >= g.fall_time() and not g._grounded():
                g.fall_acc -= g.fall_time()
                g.piece.y += 1
            hand.step(g, 1 / 60)
            rows.append(hand.row)
            assert g.piece.y - 1.0 <= hand.row <= g.piece.y + 1.0 + 1e-9 and hand.row <= floor + 1e-9
            if len(rows) > 60 and rows[-60] == rows[-1]:
                break
        steps = np.diff(rows)
        assert hand.row == pytest.approx(floor, abs=1e-6) and (steps >= -1e-9).all()
        assert steps.max() < 3.2 * max(1 / 60 / g.fall_time(), 0.02), "no hop from one row to the next"


@pytest.mark.parametrize("way", (1, -1))
@pytest.mark.parametrize("kind", [k for k in L.KINDS if k != "O"])
def test_a_turn_is_seen_from_where_it_was(kind, way):
    """The moment a piece is turned it is still seen as it was, and then it goes round to where it is now, wherever a wall pushes it."""
    for x in (3, None):                                           # free, and hard at a wall
        g = _bare(kind)
        g.piece.rot = 1
        g.piece.x = x if x is not None else min(i for i in range(-2, 6) if not L.collides(g.grid, kind, 1, i, 6))
        hand = view3d.Hand()
        hand.step(g, 1 / 60)

        def seen(hand=hand):
            at, turn = hand.cells()
            pts = np.array([(*p, 1.0) for p in at])
            return np.array(sorted(((pts @ turn.T) if turn is not None else pts)[:, :2].round(4).tolist()))

        before, (x0, y0) = seen(), (g.piece.x, g.piece.y)
        assert L.try_rotate(g.grid, g.piece, way) is not None
        hand.turned(way, g.piece.x - x0, g.piece.y - y0)
        hand.col, hand.row = g.piece.x + hand.push, g.piece.y - (g.piece.y - y0)
        assert np.abs(seen() - before).max() < 2e-3, (kind, way, x)
        for _ in range(40):
            hand.step(g, 1 / 60)
        want = np.array(sorted([art3d.at_cell(c, y) for c, y in g.piece.cells()]))
        assert np.abs(seen() - want).max() < 2e-3


def test_with_less_motion_a_piece_is_where_it_is():
    g, hand = _bare(), view3d.Hand()
    hand.step(g, 1 / 60, calm=True)
    L.try_rotate(g.grid, g.piece, 1)
    hand.turned(1, 0, 0)
    hand.step(g, 1 / 60, calm=True)
    at, turn = hand.cells()
    assert turn is None and np.allclose([p[:2] for p in at], [art3d.at_cell(c, y) for c, y in g.piece.cells()], atol=0.02)


def test_a_piece_comes_in_before_the_frame_and_not_through_it():
    """Half of a new piece is over the window. It is held out from the wall until all of it is inside."""
    g, hand = _bare("I", y=1), view3d.Hand()
    high = []
    for y in (0, 1, 2, 3, 4):
        g.piece.y = y
        for _ in range(60):
            hand.step(g, 1 / 60)
        high.append(hand.cells()[0][0][2])
    assert high == sorted(high, reverse=True) and high[0] == view3d.ABOVE and high[-1] == view3d.IN_HAND


def test_a_full_row_burns_and_is_used_up():
    g = SimpleNamespace(clear_t=0.0)
    seen = []
    for g.clear_t in np.linspace(0, bf.CLEAR_TIME, 60):
        seen.append(view3d.burning(g))
    heat, left = np.array(seen).T
    assert heat[0] == 0 and heat[-1] < 0.02 and heat.max() > 0.98 and left[0] == 1 and left[-1] == 0 and (np.diff(left) <= 0).all()
    assert left[np.argmax(heat)] > 0.95                           # first it is bright, and then it goes


def test_the_next_pieces_move_up_into_their_places(app):
    app.launch(INFO, MARATHON)
    g = app.current_game
    before = view3d.waiting(g)
    assert [w[0] for w in before] == g.bag.peek(5) and all(w[1] == art3d.LANCET for w in before)
    kind = g.bag.pop()
    just, there = view3d.waiting(g, 1.0), view3d.waiting(g, 0.0)
    assert kind == before[0][0] and [w[0] for w in just[:4]] == [w[0] for w in before[1:]]
    for a, b in zip(just[:4], before[1:], strict=True):
        assert a[2] == pytest.approx(b[2]) and a[3] == pytest.approx(b[3])          # where they waited until now
    assert [w[2:4] for w in there] == [w[2:4] for w in before]
    g._hold()
    held = view3d.waiting(g)[0]
    assert held[0] == g.hold_kind and held[1] == -art3d.LANCET and held[4] is False and len(view3d.waiting(g)) == 6


# ---------------------------------------------------------------- what flies
def test_light_flies_only_where_it_is_wanted():
    few, many = effects3d.Effects(amount=0.0), effects3d.Effects(amount=1.0)
    rows = {21: list("IOTSZJLIOT"), 20: list("IOTSZJLIOT")}
    for fx in (few, many):
        fx.burst(rows)
        fx.drop("T", [(3, 20), (4, 20), (5, 20), (4, 19)], 9)
        assert [s[0] for s in fx.streaks] == [3, 4, 5]
        assert all(s[1] >= L.HIDDEN and s[2] > s[1] for s in fx.streaks)
        fx.drop("T", [(3, 20)], 0)                                # it lay there already
        assert len(fx.streaks) == 3
    assert len(few.pool.alive) == 0 and 100 < len(many.pool.alive) <= 900
    for _ in range(80):
        many.update(1 / 60)
    assert not many.streaks and len(many.pool.alive) == 0


# ---------------------------------------------------------------- halls, made ahead
class _Made:
    def __init__(self, key, log):
        self.key, self.log, self.kept = key, log, []

    def release(self):
        self.log.append(self.key)


def _kit(threaded, make):
    kit = view3d.Kit.__new__(view3d.Kit)
    kit.ctx, kit.maker, kit.halls, kit._air, kit._sent = None, Ahead(threaded=threaded), [], {}, set()
    kit.bits = SimpleNamespace(kept=[])
    kit.air = lambda key: kit._air.setdefault(key, key)
    return kit


def test_three_halls_are_kept_and_the_oldest_goes(monkeypatch):
    log = []
    monkeypatch.setattr(view3d, "Place", lambda _ctx, key: _Made(key, log))
    kit = _kit(False, None)
    kit.want("dawn", "noon")
    assert kit.get_ready("dawn", 0.0) and kit.get_ready("noon", 0.0) and not log
    kit.want("noon", "dusk", "dawn")
    assert kit.get_ready("dusk", 0.0) and set(kit.halls) == {"noon", "dusk", "dawn"} and not log
    kit.want("dusk", "aurora", "dawn")
    assert log == ["noon"] and kit.halls == ["dusk", "aurora", "dawn"] and "noon" not in kit._sent
    kit.want("aurora", "stars", "dawn")                           # one that was asked for and never made is only forgotten
    assert log == ["noon", "dusk"] and set(kit._air) == {"dawn", "noon", "dusk"}


def test_a_hall_that_is_being_made_is_not_waited_for(monkeypatch):
    log, go, begun = [], threading.Event(), threading.Event()

    def make(_ctx, key):
        if key == "noon":
            begun.set()
            go.wait(20)
        return _Made(key, log)

    monkeypatch.setattr(view3d, "Place", make)
    kit = _kit(True, None)
    kit.want("noon")
    assert begun.wait(20) and not kit.get_ready("noon", 0.01)
    kit.want("eclipse", "dawn", "dusk")                           # somebody chose another mode meanwhile
    assert "noon" in kit.halls and not log
    go.set()
    assert kit.maker.get("noon").key == "noon"
    kit.want("eclipse", "dawn", "dusk")
    assert "noon" not in kit.halls and log == ["noon"]
    while not kit.get_ready("eclipse", 0.01):
        pass
    kit.maker.release()
    assert sorted(log) == ["dawn", "dusk", "eclipse", "noon"]


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    mp = pytest.MonkeyPatch()
    env = art3d.environment
    mp.setattr(art3d, "environment", lambda ctx, key, samples=16: env(ctx, key, samples))
    try:
        a = App(headless=True, audio=False, engine=True, window_size=SIZE, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        mp.undo()
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        mp.undo()
        pytest.skip("no OpenGL here")
    a.storage.game("blockfall")["seen_help"] = True
    yield a
    close_engine(a)
    mp.undo()


def _deal(g, seed=7):
    """The same pieces every time. A launch rolls dice of its own, whatever was seeded before it."""
    g.rng = random.Random(seed)
    g.bag = L.Bag(g.rng)
    g._spawn()


def _open(app, mode=MARATHON, lines=0, grid=None, piece=None, started=True, draw=False, calm=False, device="keyboard", seed=7):
    """A run with so many ``lines``, what lies as rows of text from below, and a ``piece`` (kind, turn, x, y) in hand. Unless ``draw``,
    everything but the 3D rendering itself takes place."""
    app.settings["reduced_motion"] = calm
    if app.current_game is not None:
        app.back_to_hub()
    app.input.release_all()
    app.launch(INFO, mode)
    g = app.current_game
    _deal(g, seed)
    g.view.shoot = lambda *_a: None
    g.input.last_device = device
    app.step(16, 1 / 30)                                          # until the window has faded in
    assert g.view.loaded and not g.started
    g.started, g.lines, g.level = started, lines, 1 + lines // 10
    v = g.view
    v.here = v.where()
    v.kit.want(v.here)
    for i, row in enumerate(grid or ()):
        g.grid[L.ROWS - 1 - i] = [0 if c == "." else L.KINDS.index(c) + 1 for c in row]
    if piece is not None:
        g.piece = L.Piece(*piece)
        g._refresh_ghost()
    g.fall_acc = 0.0
    if started:
        v.hud.ready_a, v.hud.news, v.hud.then = 0.0, None, []
    app.toasts.items.clear()
    if draw:
        del v.shoot
        app.step(1, 1 / 480)
    return g


def _picture(app):
    return np.asarray(app.engine.read())[..., :3].astype(float)


def _pixel(g, x, y):
    """Where in the picture a point of the window's plane is."""
    u, v = g.view.screen(x, y)
    return round(u / g.view.ui_size[0] * SIZE[0]), round(v / g.view.ui_size[1] * SIZE[1])


def _result(g):
    """What the results are told when the run is over."""
    over, how = g.game_over, {}
    g.game_over = lambda *a, **k: (how.update(k), over(*a, **k))
    return how


FOUR = ["IOTSZJLI.O", "OTSZJLIO.T", "TSZJLIOT.S", "SZJLIOTS.Z"]
LONG = ("I", 1, 6, 4)                                             # over the gap in all four of them


@pytest.mark.parametrize("mode", INFO.modes)
def test_both_windows_play_the_same_run(app, engine, monkeypatch, tools, mode):
    """The same keys get the same run, step by step: every piece, every row, every point."""
    runs = []
    for a in (app, engine):
        a.settings["reduced_motion"] = False
        a.storage.game("blockfall")["seen_help"] = True
        if a.current_game is not None:
            a.back_to_hub()
        a.input.release_all()
        a.launch(INFO, mode)
        g, rng, seen, down = a.current_game, random.Random(3), [], set()
        _deal(g, 5)
        if a is engine:
            g.view.shoot = lambda *_a: None
        else:
            monkeypatch.setattr(g, "draw", lambda _s: None)
        plan = last = None
        for i in range(1500):
            if i % 3 == 0:
                for k in list(down):
                    _key(k, False)
                down.clear()
                p = g.piece
                if p is not None and p is not last:
                    last, plan = p, tools.best_place(g.grid, p.kind)
                if p is None or rng.random() < 0.12:              # now and then a slip of the finger
                    k = rng.choice(ALL_KEYS)
                else:
                    k = pygame.K_UP if p.rot != plan[0] and p.kind != "O" else pygame.K_LEFT if p.x > plan[1] else pygame.K_RIGHT if p.x < plan[1] else pygame.K_SPACE
                _key(k)
                down.add(k)
            a.step(1)
            seen.append(_state(g))
            if a.top is not g:
                break
        runs.append(seen)
        for k in down:
            _key(k, False)
        a.step(1)
    assert runs[0] == runs[1]
    last = runs[0][-1]
    assert last[1] > 2000 and last[2] >= 8 and len({s[2] for s in runs[0]}) > 3   # it was a real run


def test_the_view_never_touches_the_games_chance(engine):
    g = _open(engine, grid=FOUR, piece=LONG, draw=True)
    v = g.view
    random.seed(9)
    np.random.seed(9)
    want = random.random(), np.random.random()
    random.seed(9)
    np.random.seed(9)
    dice, bag = g.rng.getstate(), g.bag.peek(5)
    v.event("turn", way=1, dx=0, dy=0)
    v.event("drop", stone="T", cells=[(3, 20), (4, 20)], rows=6)
    v.event("clear", rows={21: list("IOTSZJLIOT")}, spin=False)
    v.event("award", label="Quad", points=800, b2b=True, combo=2)
    v.event("next")
    for _ in range(3):
        v.draw(engine.engine.gfx)
    assert (random.random(), np.random.random()) == want and g.rng.getstate() == dice and g.bag.peek(5) == bag


def _run(engine, g, frames, every=30, until=None):
    """On with the game, with a frame drawn every so often: that is enough for a slow computer."""
    for i in range(frames):
        if engine.top is not g or (until and until()):
            return i
        if i % every == 0:
            g.view.__dict__.pop("shoot", None)
        else:
            g.view.shoot = lambda *_a: None
        engine.step(1)
    return frames


def test_four_rows_let_their_light_go(engine):
    """A quad, from the key to the next piece: it is told under the window, the rest comes down, and nothing is left behind."""
    g = _open(engine, lines=12, grid=[*FOUR, "II....OO.."], piece=LONG)
    v = g.view
    _key(pygame.K_SPACE)
    engine.step(1)
    _key(pygame.K_SPACE, False)
    assert g.state == "clear" and g.clear_rows == [18, 19, 20, 21] and not v.sight.fx.streaks[0][2] < 18
    assert not g.trails and len(v.sight.fx.pool.alive) > 200
    _run(engine, g, 30, 99, until=lambda: view3d.burning(g)[0] > 0.9)
    assert view3d.burning(g)[0] > 0.9 and (v.hud.news.words, v.hud.news.below) == ("Quad", "+1,600") and v.hud.score < g.score
    _run(engine, g, 60, 4)
    assert g.state == "play" and g.lines == 16 and g.quads == 1 and v.hud.news is not None and v.sight.hand.piece is g.piece
    assert [bool(c) for c in g.grid[21]] == [c != "." for c in "II....OO.."]
    g.piece.y = 2
    _run(engine, g, 90, 30)
    assert v.hud.news is None and not v.sight.fx.streaks and round(v.hud.score) == g.score
    assert engine.engine.ctx.error == "GL_NO_ERROR"


def test_the_last_line_of_a_marathon(engine):
    g = _open(engine, lines=147, grid=FOUR, piece=LONG)
    how = _result(g)
    assert g.view.here == "stars"
    _key(pygame.K_SPACE)
    engine.step(1)
    _key(pygame.K_SPACE, False)
    _run(engine, g, 900)
    assert engine.top is not g and g.over and how["won"] and g.lines == 151
    assert engine.engine.ctx.error == "GL_NO_ERROR"


def test_two_minutes_are_over(engine):
    """The sand, the clock on the left and the eclipse all go by the time that is left."""
    g = _open(engine, ULTRA, lines=20, grid=FOUR[:2], piece=("T", 0, 3, 4), draw=True)
    v = g.view
    assert v.here == "eclipse" and v.kit.air("eclipse")[1].share == pytest.approx(0.0, abs=0.02)
    g.time_left = 30.0
    v.shoot(engine.engine.gfx)
    assert v.kit.air("eclipse")[1].share == pytest.approx(0.75, abs=1e-6)
    g.time_left = 0.2
    _run(engine, g, 900)
    assert engine.top is not g and g.over and engine.engine.ctx.error == "GL_NO_ERROR"


def test_a_full_window_goes_dark_from_below(engine):
    rows = [("IOTSZJLIOT"[i % 7:] + "IOTSZJLIOT")[:9].ljust(10, ".") for i in range(19)]
    g = _open(engine, lines=61, grid=rows, piece=("O", 0, 3, 1), draw=True)
    lit, how = _picture(engine), _result(g)
    g._die()
    x, low = _pixel(g, *art3d.at_cell(2, L.ROWS - 2))
    _x, high = _pixel(g, *art3d.at_cell(2, L.HIDDEN + 3))
    dark = []
    _run(engine, g, 300, 20, until=lambda: dark.append(view3d.gone_out(g)) or dark[-1] >= 8)
    g.view.__dict__.pop("shoot", None)
    g.view.shoot(engine.engine.gfx)
    now = _picture(engine)
    assert dark == sorted(dark) and now[low - 6:low + 6, x - 6:x + 6].mean() < 0.35 * lit[low - 6:low + 6, x - 6:x + 6].mean()
    assert now[high - 6:high + 6, x - 6:x + 6].mean() > 0.8 * lit[high - 6:high + 6, x - 6:x + 6].mean()
    _run(engine, g, 900)
    assert engine.top is not g and g.over and how["title"] == story.title(g) and not how.get("won")


# ---------------------------------------------------------------- from one hour to the next
def _into_noon(engine, calm=False):
    g = _open(engine, lines=27, grid=FOUR, piece=LONG, draw=True, calm=calm)
    v = g.view
    v.kit.want("dawn", "noon")
    v.kit.get_ready("noon", 0.0)
    old = _picture(engine)
    _key(pygame.K_SPACE)
    engine.step(1)
    _key(pygame.K_SPACE, False)
    return g, v, old


def test_the_light_of_another_hour_runs_over_the_window_first(engine):
    g, v, old = _into_noon(engine)
    assert v.here == "noon" and v.kit.change.on and g.state == "clear"
    # the walls to the left and right are still those of the hour before, and by the time there is a piece the window is the new one's
    _run(engine, g, 60, 1, until=lambda: g.state == "play")
    assert v.kit.change.on and g.lines == 31
    mid = _picture(engine)
    assert np.abs(mid[60:-60, :24] - old[60:-60, :24]).mean() < 3.0
    v.kit.change.t, saved = None, v.kit.change.t                  # the same moment, without the old picture
    v.shoot(engine.engine.gfx)
    v.hud.draw(engine.engine.gfx, 0.0)
    new = _picture(engine)
    v.kit.change.t = saved
    (x0, y1), (x1, y0) = _pixel(g, -art3d.SIDE, art3d.SILL), _pixel(g, art3d.SIDE, art3d.TOP)
    assert np.abs(new[y0:y1, x0:x1] - mid[y0:y1, x0:x1]).mean() < 1.5, "nothing of the old hour lies over the field"
    assert np.abs(new[60:-60, :24] - old[60:-60, :24]).mean() > 15
    _run(engine, g, 110, 40)
    assert not v.kit.change.on and engine.engine.ctx.error == "GL_NO_ERROR"
    assert v.hud.then or (v.hud.news.words, v.hud.news.below) == (art3d.LOOKS["noon"].name, art3d.LOOKS["noon"].hour)


def test_with_less_motion_one_hour_fades_into_the_next(engine):
    g, v, old = _into_noon(engine, calm=True)
    assert v.kit.change.on and v.sway() == (0.0, 0.0)
    first = np.abs(_picture(engine)[60:-60] - old[60:-60]).mean()
    _run(engine, g, 24, 1)
    then = np.abs(_picture(engine)[60:-60] - old[60:-60]).mean()
    _run(engine, g, 90, 89)
    assert not v.kit.change.on and first < then and v.clock == 0.0


def test_an_hour_that_is_not_ready_yet_is_waited_for_while_you_play(engine, monkeypatch):
    g = _open(engine, lines=29)
    v = g.view
    ready = v.kit.get_ready
    monkeypatch.setattr(v.kit, "get_ready", lambda key, s: key != "noon" and ready(key, s))
    g.lines, g.level, g.piece.y = 30, 4, 2
    at = g.piece.y
    engine.step(50)
    assert v.here == "dawn" and not v.kit.change.on and g.piece.y > at
    monkeypatch.undo()
    engine.step(1)
    assert v.here == "noon"


def test_nothing_begins_before_the_first_hall_is_there(engine, monkeypatch):
    engine.back_to_hub()
    monkeypatch.setattr(view3d.FallView, "_ready", lambda self, _s: False)
    engine.settings["reduced_motion"] = False
    engine.launch(INFO, ULTRA)
    g = engine.current_game
    _key(pygame.K_SPACE)
    engine.step(40)
    _key(pygame.K_SPACE, False)
    assert not g.view.loaded and not g.started and g.run_time == 0 and g.time_left == bf.ULTRA_TIME and g.view.hud.waited > hud3d.WAIT
    monkeypatch.undo()
    engine.step(2)
    assert g.view.loaded and not g.started


# ---------------------------------------------------------------- hands
def test_it_begins_with_whatever_you_have_in_your_hand(engine):
    for begin in (lambda: _key(pygame.K_RETURN), lambda: _button((480, 300)), lambda: _finger(pygame.FINGERDOWN, 4, 0.5, 0.5)):
        g = _open(engine, started=False)
        x, y = g.piece.x, g.piece.y
        begin()
        engine.step(2)
        assert g.started and (g.piece.x, g.piece.y) == (x, y) and not any(map(any, g.grid))
        _key(pygame.K_RETURN, False)
        _button((480, 300), False)
        _finger(pygame.FINGERUP, 4, 0.5, 0.5)
        engine.step(1)


def _at(g, name):
    x, y = g.view.hud.buttons[name].center
    w, h = g.view.ui_size
    return x / w, y / h


def test_two_thumbs_at_once(engine):
    """One holds a direction and the other turns, and each lets go for itself."""
    g = _open(engine, device="touch", piece=("T", 0, 3, 4))
    engine.step(1)
    _finger(pygame.FINGERDOWN, 1, *_at(g, "right"))
    engine.step(2)
    assert g.vheld == {"right"} and g.piece.x == 4
    _finger(pygame.FINGERDOWN, 2, *_at(g, "cw"))
    # (the system plays the first finger as a mouse as well: it must not press anything twice)
    _button((5, 5))
    engine.step(1)
    assert g.piece.rot == 1 and g.vheld == {"right"}
    _finger(pygame.FINGERUP, 2, *_at(g, "cw"))
    engine.step(30)
    assert g.piece.rot == 1 and g.vheld == {"right"} and g.piece.x == max(x for x in range(9) if not L.collides(g.grid, "T", 1, x, 4))
    _finger(pygame.FINGERDOWN, 3, *_at(g, "down"))
    engine.step(1)
    assert g.vheld == {"right", "down"} and g.fall_time() < L.fall_interval(1) / 5
    _finger(pygame.FINGERUP, 1, *_at(g, "right"))
    _finger(pygame.FINGERUP, 3, *_at(g, "down"))
    engine.step(1)
    assert not g.vheld and not g.holding
    _button((5, 5), False)
    engine.step(1)


def test_a_finger_and_a_mouse_find_every_button(engine):
    def tap(pos):
        _button(pos)
        engine.step(1)
        _button(pos, False)
        engine.step(1)

    g = _open(engine, device="mouse", piece=("T", 0, 3, 4))
    engine.step(20)
    k = SIZE[0] / g.view.ui_size[0]
    spots = {n: (r.centerx * k, r.centery * k) for n, r in g.view.hud.buttons.items()}
    tap(spots["left"])
    tap(spots["ccw"])
    assert g.piece.x == 2 and g.piece.rot == 3
    kind = g.piece.kind
    tap(spots["hold"])
    assert g.hold_kind == kind
    g.can_hold = True
    held = g.view.hud.held.center                                 # the stone itself can be touched as well
    other = g.piece.kind
    tap((held[0] * k, held[1] * k))
    assert g.piece.kind == kind and g.hold_kind == other
    tap(spots["hard"])
    assert any(g.grid[L.ROWS - 1])
    tap(spots["pause"])
    assert engine.top is not g and g.vpressed == {"pause"}
    engine.pop()
    engine.step(2)
    assert engine.top is g


SHAPES = ((1920, 1080), (1440, 1080), (1350, 1080), (1728, 1080), (2520, 1080), (3840, 1080), (1080, 1080), (720, 1080), (608, 1080))


@pytest.mark.parametrize("size", SHAPES)
def test_buttons_keep_off_the_field_and_off_each_other(engine, size):
    g = _open(engine, device="touch")
    v = g.view
    v.ui_size = size
    v.cam = art3d.camera(v.aspect)
    hud = v.hud
    hud.layout()
    (x0, y1), (x1, y0) = v.screen(-art3d.SIDE, art3d.SILL), v.screen(art3d.SIDE, art3d.TOP)
    field = pygame.Rect(x0, y0, x1 - x0, y1 - y0)
    side = art3d.LANCET + art3d.LANCET_HALF
    whole = pygame.Rect(v.screen(-side, art3d.TOP)[0], y0, v.screen(side, 0)[0] - v.screen(-side, 0)[0], y1 - y0)
    assert set(hud.buttons) == set(hud3d.NAMES) == {*bf.BUTTONS, "pause"}
    spots = list(hud.buttons.items())
    for i, (name, spot) in enumerate(spots):
        assert pygame.Rect(0, 0, *size).contains(spot) and not spot.colliderect(field), (name, size)
        assert min(spot.w, spot.h) >= 44 and (name == "pause" or not spot.colliderect(whole)), (name, size)
        assert not any(spot.colliderect(o) for _n, o in spots[i + 1:]), (name, size)
        assert hud.at(spot.center) == name
    assert whole.contains(hud.held) and not hud.held.colliderect(field)
    # what is told stands under the window, and trophies over the buttons
    assert y1 < hud.line - 44 * min(1.0, size[0] / 900) and hud.line + 46 * min(1.0, size[0] / 900) < size[1]
    if not hud.beside:
        assert hud.line + 46 * min(1.0, size[0] / 900) <= min(r.top for n, r in spots if n != "pause")
    hud.touch_a = 1.0
    assert size[1] - g.toast_low <= min(r.top for n, r in spots if n in ("left", "right", "down"))
    hud.touch_a = 0.0
    assert g.toast_low == 40.0 and g.toast_corner


# ---------------------------------------------------------------- what is said
class _Ink:
    """Stands in for the canvas: remembers the words and where they were."""

    def __init__(self):
        self.words = []

    def text(self, text, x, y, size=16, color=(), **kw):
        self.words.append((str(text), x, y, size, tuple(color), kw))

    def measure(self, text, size=16, weight="medium"):
        return len(str(text)) * size * 0.5

    def __getattr__(self, _name):
        return lambda *a, **k: None


def _words(g, dt=1 / 60):
    ink = _Ink()
    g.view.hud.draw(SimpleNamespace(begin_ui=lambda: ink, icons=ink), dt)
    return ink.words


@pytest.mark.parametrize(("device", "start", "keys"), [("keyboard", "Press any key to start", ("Space", "Drop")), ("mouse", "Click to start", ("Drop",)),
                                                       ("touch", "Touch to start", ("Turn", "Faster")), ("gamepad", "Press any button", ("X", "Hold"))])
def test_it_says_how_to_begin(engine, device, start, keys):
    g = _open(engine, started=False, device=device)
    engine.step(20)
    said = {w[0] for w in _words(g)}
    assert start in said and set(keys) <= said and "Empty" in said and "0 / 150" in said
    g.started = True
    for _ in range(90):
        said = {w[0] for w in _words(g)}
    assert start not in said and ({"Drop"} <= said) == (device in ("mouse", "touch"))


def test_nothing_is_told_in_front_of_the_field(engine):
    g = _open(engine, lines=29, grid=FOUR)
    v = g.view
    (x0, y1), (x1, y0) = v.screen(-art3d.SIDE, art3d.SILL), v.screen(art3d.SIDE, art3d.TOP)
    v.event("award", label="T-Spin Double", points=123456, b2b=True, combo=12)
    v.event("hall")
    told = set()
    for _ in range(400):
        for text, x, y, _size, color, _kw in _words(g):
            told.add(text)
            assert not (x0 < x < x1 and y0 < y < y1) or color[3:] == (0,), text
    assert {"T-Spin Double", "Back-to-back   Combo x12   +123,456", v.look.name, v.look.hour, "Hold", "Next"} <= told


def test_the_last_seconds_are_red(engine):
    g = _open(engine, ULTRA)

    def clock():
        return next(w for w in _words(g) if ":" in w[0])

    for left, text, red in ((120.0, "2:00", False), (59.2, "1:00", False), (10.6, "0:11", False), (9.4, "0:10", True), (0.3, "0:01", True)):
        g.time_left = left
        word = clock()
        assert word[0] == text and (word[4][1] < 200) == red, left
    assert "20" in {w[0] for w in _words(g)} or g.lines != 20


# ---------------------------------------------------------------- the staging tool
def test_the_staged_moments_are_what_they_say(engine, tools, monkeypatch):
    stage = tools.Stager(engine, INFO, True)
    monkeypatch.setattr(stage, "shown", lambda: None)
    engine.settings["reduced_motion"] = False
    if engine.current_game is not None:
        engine.back_to_hub()
    for name in ("turn", "burn", "touch"):
        getattr(stage, name)()
        g = stage.g
        if name == "turn":
            assert 25 < abs(g.view.sight.hand.turn) < 65
        elif name == "burn":
            assert g.state == "clear" and len(g.clear_rows) == 4 and view3d.burning(g)[0] > 0.9
        else:
            assert "right" in g.vheld and g.view.hud.touch_a > 0.9
    engine.input.touches.clear()
    engine.back_to_hub()


def test_gold_turns_into_lead():
    gold = (1.0, 0.7, 0.2, 1.0)
    assert view3d.gold_to_lead(gold, 0.0) == pytest.approx(gold) and view3d.gold_to_lead(gold, 1.0) == pytest.approx((*stones3d.LEAD[:3], 1.0))
    assert math.isclose(view3d.gold_to_lead(gold, 0.5)[0], (1.0 + stones3d.LEAD[0]) / 2, rel_tol=1e-6)
