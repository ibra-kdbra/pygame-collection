"""Tumble Block in the engine window: the same game as in the classic one, a block that is drawn where the rules have it and
never through a floor, levels that are ready before you get to them, and a level select that answers where it is drawn."""

import itertools
import math
import random
import time

import numpy as np
import pygame
import pytest

from arcadium.engine.assets import PACKAGE_ROOT
from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.block_roll import art3d, hud3d, menu3d, rules, view3d
from arcadium.games.block_roll import game as tb
from arcadium.games.block_roll import temple3d as tp
from arcadium.games.block_roll.levels import LEVELS, ORDER, PARS

from .conftest import close_engine

SIZE = (480, 270)
SHAPES = [(1920.0, 1080.0), (1728.0, 1080.0), (1440.0, 1080.0), (2560.0, 1080.0), (3840.0, 1080.0)]


# ---------------------------------------------------------------- in both windows
def test_the_classic_window_still_draws_itself(app):
    app.launch(by_id("block_roll"))
    app.step(3)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False) and g.view_size == (tb.WIDTH, tb.HEIGHT)
    picture = pygame.Surface((tb.WIDTH, tb.HEIGHT))
    g.draw(picture)
    for i in (0, 7, 18):
        g.load_level(i)
        app.step(60, 1 / 30)
        assert g.board is not None and g.phase == "idle"
        cube, d = tb.solve(g.level)[0]
        g._start_roll(d)
        app.step(8, 1 / 30)
        g.draw(picture)


def test_a_level_says_what_is_on_it():
    said = [tb.features(lv) for lv in LEVELS]
    assert said[0] == "Solid ground" and said[6] == "Breaking floors" and said[7] == "Round plates, bridges"
    assert said[16] == "Round plates, square plates, bridges" and "a splitter" in said[18].lower()


def test_a_tip_comes_where_something_is_new(app):
    """Once each, on the first level that has it, and in the words of what the level really holds."""
    app.launch(by_id("block_roll"))
    g = app.current_game
    said = {}
    for i in range(len(LEVELS)):
        g.idx = i
        if g.tip():
            said[i] = g.tip()
    assert list(said) == [0, 6, 7, 12, 18, 19]
    for i, words in ((6, "Cracked"), (7, "Round"), (12, "Square"), (18, "splitter"), (19, "join")):
        assert words in said[i]
    seen = set()
    for i, lv in enumerate(LEVELS):
        kinds = {k for k, _g in lv.tiles.values()} - seen
        new = {rules.FRAGILE: 6, rules.SOFT: 7, rules.HARD: 12, rules.TELE: 18}
        assert all(new[k] == i for k in kinds if k in new)
        seen |= kinds


def test_three_stars_are_for_the_fewest_moves_and_the_results_say_so(app, monkeypatch):
    app.launch(by_id("block_roll"))
    g = app.current_game
    told = {}
    monkeypatch.setattr(g, "game_over", lambda *a, **k: told.update(k))
    g.load_level(0)
    app.step(60, 1 / 30)
    for _cube, d in tb.solve(g.level):
        g._start_roll(d)
        app.step(12, 1 / 30)
    app.step(90, 1 / 30)
    assert told["title"] == "Flawless" and told["subtitle"] == "There is no shorter way."
    assert told["stats"][:3] == [("First Roll", "3 stars"), ("Moves", PARS[0]), ("Fewest there are", PARS[0])]


# ---------------------------------------------------------------- how it falls
def _falls(level):
    """Every way to lose the block, or a cube, that can be come to: (before, move, cube, step)."""
    todo, seen, out = [level.initial()], {level.initial()}, []
    while todo and len(seen) < 400:
        st = todo.pop(0)
        for cube, d in itertools.product((0, 1) if st[0] else (0,), range(4)):
            got = rules.step(level, st, d, cube)
            if got is None:
                continue
            if got.fell:
                out.append((st, d, cube, got))
            elif not got.won and got.state not in seen:
                seen.add(got.state)
                todo.append(got.state)
    return out


def _grid(half):
    """Points all over and inside a box that is ``half`` as big."""
    return np.array(list(itertools.product(*(np.linspace(-0.98, 0.98, n) * h for n, h in zip((5, 9, 5), half, strict=True)))))


@pytest.mark.parametrize("i", [2, 3, 5, 8, 9, 13, 16, 19, 22, 23])
def test_what_falls_misses_every_post_and_ends_up_in_the_water(i):
    level = LEVELS[i]
    seen = set()
    for _st, d, cube, got in _falls(level):
        whole = got.state[0] == 0
        mine = rules.cells(got.state) if whole else (rules.cells(got.state)[cube],)
        open_ = [c for c in mine if not level.has_floor(c, got.state[-1])]
        if (mine, d, got.state[-1]) in seen:
            continue
        seen.add((mine, d, got.state[-1]))
        m = art3d.pose(level, got.state, cube)
        dx, dz = rules.DIRS[d]
        tip = view3d.Tip(level, got.state, None if whole else cube, m, (dx, -dz), got.why)
        assert np.allclose(tip.at(0.0), m, atol=1e-6), "it starts where it was"
        assert tip.at(0.95)[1, 3] < tp.WATER, "it is in the lake before it is set back"
        if got.why == "fragile":
            continue
        pts = _grid((tp.HALF, 1.0 if whole else tp.HALF, tp.HALF))
        before = None
        for t in np.linspace(0.0, 0.9, 37):
            now = tip.at(t)
            assert np.allclose(now[:3, :3].T @ now[:3, :3], np.eye(3), atol=1e-5)
            p = pts @ now[:3, :3].T + now[:3, 3]
            if before is not None:
                assert np.abs(p - before).max() < 0.75, "and never jumps"
            before = p
            low = p[p[:, 1] < -0.02]
            for cell in level.tiles:
                if not level.has_floor(cell, got.state[-1]):
                    continue
                x, _y, z = tp.place(level, cell)
                deep = 0.5 - np.maximum(np.abs(low[:, 0] - x), np.abs(low[:, 2] - z))
                tight = tip.tips and tip.wide < 2                      # it cannot turn down through a hole of its own width without a scrape
                assert deep.max(initial=0.0) < (0.45 if tight else 0.06), (i, mine, d, round(t, 2), open_)
    assert seen


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    """Bare lakes under an empty sky: what is tested here is what happens in them."""
    from arcadium.app import App
    from arcadium.core.storage import Storage

    mp = pytest.MonkeyPatch()
    dress = art3d.lk.dress
    mp.setattr(art3d.lk, "dress", lambda plan, key: {k: v for k, v in dress(plan, key).items() if k[0] in ("lantern", "crystal")})
    env = art3d.environment
    mp.setattr(art3d, "environment", lambda ctx, look, **_k: env(ctx, look, size=(128, 64), samples=16))
    try:
        a = App(headless=True, audio=False, engine=True, window_size=SIZE, storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        mp.undo()
        pytest.skip(f"no OpenGL here: {e}")
    if a.engine is None:
        mp.undo()
        pytest.skip("no OpenGL here")
    a.storage.game("block_roll")["seen_help"] = True
    a.strict = True                                         # a crash is a failure here, not a way back to the hub
    yield a
    close_engine(a)
    mp.undo()


def _open(app, level=None, cleared=0, draw=False):
    """The game in the engine window, on the level select or on a level. Unless ``draw``, everything but the 3D rendering
    itself takes place."""
    app.settings["reduced_motion"] = False
    if app.current_game is not None:
        app.back_to_hub()
    data = app.storage.game_data("block_roll")
    data["levels"] = {str(i): {"moves": PARS[i] + 1, "stars": 2} for i in range(cleared)}
    data["last"], data["order"] = 0, ORDER
    tb.TumbleBlock._resume = None                           # (what a restart goes on with: there is no hub here that would forget it)
    app.launch(by_id("block_roll"))
    g = app.current_game
    g.view.r.__dict__.pop("render", None)
    if not draw:
        g.view.r.render = lambda _frame: None
    if level is not None:
        g.load_level(level)
        app.step(60, 1 / 30)
        assert g.phase == "idle"
    app.toasts.items.clear()
    return g


def _until(app, met, most=400, step=1 / 30):
    for _ in range(most):
        if met():
            return
        app.step(1, step)
    raise AssertionError("it never happened")


def _go(app, g, cube, d, step=1 / 30):
    if cube is not None and cube != g.active:
        g._set_active(cube)
    assert g._start_roll(d) is not False
    _until(app, lambda: g.phase in ("idle", "win") or g.over, step=step)


def _pressed(app, rect):
    """A click in the middle of ``rect`` (interface pixels)."""
    k = app.engine.window_size[1] / 1080
    pos = (round(rect.centerx * k), round(rect.centery * k))
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(1, 1), buttons=(0, 0, 0), touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=False))
    app.step(1)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))
    app.step(1)


def _button(g, key):
    return g._button_rect(next(b for b in g.buttons if b.key == key))


def _state(g):
    return (g.idx, g.screen, g.phase, g.state, g.moves, g.undos, g.hints, g.active, round(g.level_time, 9), round(g.cam_yaw, 9), g.broken,
            [(b.vis, tuple(round(v, 9) for v in (*b.c, b.off_y))) for b in (g.block, *g.cubes)], {k: round(v, 9) for k, v in g.prog.items()})


@pytest.mark.parametrize("level", [3, 8, 14, 21])
def test_both_windows_play_the_same_game(app, engine, level):
    """The same hand on the same level gives the same game, to the last decimal."""
    runs = []
    for a in (app, engine):
        if a is engine:
            g = _open(a)
        else:
            a.launch(by_id("block_roll"))
            g = a.current_game
        g.load_level(level)
        hand = random.Random(level)
        way = list(tb.solve(g.level))
        for cube, d in way[:len(way) // 2]:                 # half of the way as it should be, then whatever comes
            _until(a, lambda g=g: g.phase == "idle")
            _go(a, g, cube, d)
        seen = []
        for _ in range(60):
            do = hand.random()
            if do < 0.7:
                g._queue_dir(hand.randrange(4))
            elif do < 0.8:
                g._undo()
            elif do < 0.86:
                g._swap_cube()
            elif do < 0.92:
                g._rotate(hand.choice((-1, 1)))
            elif do < 0.95:
                g._show_hint()
            a.step(7, 1 / 30)
            if g.phase == "win":                            # (from here on each window has its own way of saying so)
                break
            seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1]
    assert len({s[3] for s in runs[0]}) > 6


def test_all_levels_from_the_first_to_the_last(engine):
    """Every level can be opened, played to its end in the fewest moves, and saved with three stars; the next one opens."""
    g = _open(engine)
    for i, level in enumerate(LEVELS):
        assert g._unlocked(i)
        if i == 0:
            _pressed(engine, g._card_rect(0))
        assert g.screen == "play" and g.idx == i and g.native and g.view.loaded
        _until(engine, lambda g=g: g.phase == "idle")
        assert g.view.shown == i
        for cube, d in rules.solve(level):
            _go(engine, g, cube, d)
            if g.phase == "idle":                           # it is drawn on the cells the rules say, and the bridges stand as they should
                for which, m in g.view.bodies():
                    off = m[:3, 3] - art3d.pose(level, g.state, which or 0)[:3, 3]
                    assert abs(off[0]) < 0.02 and abs(off[2]) < 0.02 and -0.07 < off[1] < 0.02         # but for the floor that gives a little
        assert g.phase == "win"
        entry = engine.storage.game_data("block_roll")["levels"][str(i)]
        assert entry["stars"] == 3 and entry["moves"] == PARS[i], "from the moment the block is home"
        _until(engine, lambda: g.over)
        engine.step(3)
        assert engine.top is g, "the panel over the level is its results"
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, unicode="", scancode=0))
        engine.step(1)
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_RETURN, mod=0, unicode="", scancode=0))
        engine.step(1)
    assert g.screen == "select" and g._total_stars() == 72 and engine.current_game is g


# ---------------------------------------------------------------- the block, and which end of it is which
def test_the_block_never_jumps_and_its_ends_stay_where_they_come_to_lie(engine):
    """Followed from frame to frame through a whole level, no corner of the block moves farther than a roll can take it."""
    g = _open(engine, 10)
    corners = np.array([(x, y, z, 1.0) for x in (-0.5, 0.5) for y in (-1.0, 1.0) for z in (-0.5, 0.5)])
    last, most, moves = None, 0.0, 0
    for _cube, d in rules.solve(g.level)[:-1]:
        g._start_roll(d)
        moves += 1
        while g.phase != "idle":
            engine.step(1, 1 / 240)
            (which, m), = g.view.bodies()
            now = corners @ m.T
            if last is not None:
                most = max(most, np.abs(now - last).max())
            last = now
    assert moves > 8 and 0.02 < most < 0.2
    assert not np.allclose(g.view.lie[0], np.eye(3)), "the game itself has set it down afresh each time"


def test_undo_gives_the_ends_back_too(engine):
    g = _open(engine, 4)
    lay = []
    way = rules.solve(g.level)[:5]
    for cube, d in way:
        engine.step(60, 1 / 60)                             # until it has done rocking, and its floors swinging
        lay.append(g.view.bodies()[0][1])
        _go(engine, g, cube, d)
    for m in reversed(lay):
        g._undo()
        engine.step(60, 1 / 60)
        assert np.allclose(g.view.bodies()[0][1][:3, :3] / g.block.scale, m[:3, :3], atol=1e-4)
    assert g.moves == 0 and not g.view.past


@pytest.mark.parametrize("level", [19, 23])
def test_joined_cubes_keep_their_colours_where_they_were(engine, level):
    g = _open(engine, level)
    joined = 0
    for cube, d in rules.solve(g.level):
        cubes = [m[:3, 3] for _w, m in g.view.bodies()] if g.state[0] == 1 else None
        _go(engine, g, cube, d)
        if cubes and g.state[0] == 0 and g.phase == "idle":
            joined += 1
            (_which, m), = g.view.bodies()
            blue, pink = (h[:3, 3] + h[:3, :3] @ (0, 0.5, 0) for h in g.view.block.halves(m))
            still = 1 - cube                                # one cube rolled, the other was there already
            assert np.abs((blue, pink)[still] - cubes[still])[[0, 2]].max() < 0.02
    assert joined


# ---------------------------------------------------------------- floors
def _ruin(app, g, why):
    """Lose the block for a reason."""
    level = g.level
    todo, way = [g.state], {g.state: ()}
    while todo:
        s = todo.pop(0)
        for cube, d in itertools.product((0, 1) if s[0] else (None,), range(4)):
            got = rules.step(level, s, d, cube or 0)
            if got is None or got.won:
                continue
            if got.fell and got.why == why:
                for c, k in way[s]:
                    _go(app, g, c, k)
                if cube is not None:
                    g._set_active(cube)
                g._start_roll(d)
                _until(app, lambda: g.phase == "fall")
                return got
            if not got.fell and got.state not in way:
                way[got.state] = (*way[s], (cube, d))
                todo.append(got.state)
    raise AssertionError(f"no way to {why}")


def test_a_broken_floor_is_gone_and_comes_back(engine):
    g = _open(engine, 6)
    v = g.view
    _ruin(engine, g, "fragile")
    cell = g.broken
    site = v.kit.site(6)
    n = site.board.where[cell]
    assert len(v.fx3d.pieces) >= 5 and v.fx3d.chips.alive is not None
    engine.step(6, 1 / 30)
    assert v._loose()[cell] > 0.3 and v.lows(site, v._loose())[n] > 0.3
    _until(engine, lambda: g.phase == "drop", step=1 / 60)
    assert g.broken is None
    engine.step(1, 1 / 60)
    first = v.lows(site, v._loose())[n]
    assert 2.0 < first < view3d.DEEP, "it comes up from where it had gone"
    engine.step(20, 1 / 60)
    assert abs(v.lows(site, v._loose())[n]) < 0.05


def test_a_fall_makes_a_splash_once_and_in_frost_goes_through_the_ice(engine):
    for level in (3, 14):
        g = _open(engine, level)
        v = g.view
        splashes = []
        real = v.fx3d.splash
        v.fx3d.splash = lambda *a, real=real, splashes=splashes, **k: splashes.append(a) or real(*a, **k)
        try:
            _ruin(engine, g, "void")
            _until(engine, lambda g=g: g.phase != "fall", step=1 / 60)
        finally:
            del v.fx3d.splash
        assert len(splashes) == 1 and v.fx3d.frozen == (level == 14)
        assert len(v.fx3d.drops.alive) and bool(len(v.fx3d.chips.alive)) == (level == 14)


def test_bridges_come_up_with_the_game_and_never_jump(engine):
    g = _open(engine, 7)
    v, board = g.view, g.view.kit.site(7).board
    mine = [board.where[c] for c, (k, _g) in g.level.tiles.items() if k == rules.BRIDGE]
    others = [n for n in range(len(board.order)) if n not in mine]
    group = next(gr for k, gr in g.level.tiles.values() if k == rules.BRIDGE)
    assert np.allclose(v.lows(v.kit.site(7), {})[mine], tp.SUNK), "closed bridges wait below"
    for _cube, d in rules.solve(g.level):
        g._start_roll(d)
        while g.phase != "idle" and not g.prog[group]:
            engine.step(1, 1 / 60)
        if g.prog[group]:
            break
        _until(engine, lambda: g.phase == "idle")
    assert group in v.pulses and [n[0] for n in v.hud.notes] == ["Bridge up"]
    before = v.lows(v.kit.site(7), {})
    while g.prog[group] < 1.0:
        engine.step(1, 1 / 60)
        now = v.lows(v.kit.site(7), {})
        assert (now[mine] <= before[mine] + 0.02).all() and (before[mine] - now[mine]).max() < 0.35 and np.abs(now[others]).max() < 0.07
        before = now
    engine.step(60, 1 / 60)
    assert np.abs(v.lows(v.kit.site(7), {})).max() < 0.01
    g._restart()
    engine.step(1, 1 / 60)
    low = v.lows(v.kit.site(7), {})[mine]
    assert 0 < low.max() < 0.55, "after a restart they go down, and don't just vanish"
    engine.step(30, 1 / 60)
    assert np.allclose(v.lows(v.kit.site(7), {})[mine], tp.SUNK)


def test_a_new_level_comes_up_out_of_its_lake_before_the_block(engine):
    g = _open(engine)
    g.load_level(2)
    engine.step(1, 1 / 60)
    v, site = g.view, g.view.kit.site(2)
    low = v.lows(site, {})
    assert low.min() > 2.0 and v.bodies() == [], "everything is still down, and the block out of sight"
    start = site.board.where[g.level.start]
    engine.step(12, 1 / 60)
    low = v.lows(site, {})
    assert low[start] < low.max(), "from the start on"
    _until(engine, lambda: v.bodies() and v.bodies()[0][1][1, 3] < 3.0, step=1 / 60)
    assert np.abs(v.lows(site, {})).max() < 0.1, "before the block is down, its floors are up"
    _until(engine, lambda: g.phase == "idle", step=1 / 60)
    engine.step(60, 1 / 60)
    assert np.abs(v.lows(site, {})).max() < 0.01


def test_the_way_home_ends_inside_the_shaft(engine):
    g = _open(engine, 0)
    v = g.view
    for _cube, d in rules.solve(g.level):
        g._start_roll(d)
        _until(engine, lambda: g.phase in ("idle", "win"), step=1 / 60)
    x, _y, z = v.spot(g.level.goal, 0.0)
    tops = []
    while g.phase == "win" and v.bodies():
        (_w, m), = v.bodies()
        assert m[0, 3] == pytest.approx(x) and m[2, 3] == pytest.approx(z)
        wide = np.linalg.norm(m[:3, 0])
        top = m[1, 3] + wide
        assert top > 0 or wide < 0.95, "once it is under the floor it is slimmer than its post"
        tops.append(top)
        engine.step(1, 1 / 60)
    assert tops[0] > 1.5 and tops[-1] < -0.8 and all(b < a for a, b in itertools.pairwise(tops))


# ---------------------------------------------------------------- ready before you get there
def test_the_game_waits_until_the_level_shows(engine):
    g = _open(engine)
    keep = g.view.kit.warm
    g.view.kit.warm = lambda *_a, **_k: False
    try:
        g.view.kit._sent.discard(5)
        g.load_level(5)
        before = (g.phase, g.phase_t, g.level_time)
        engine.step(30)                                     # the loading picture
        assert not g.view.loaded and (g.phase, g.phase_t, g.level_time) == before
    finally:
        g.view.kit.warm = keep
    engine.step(3)
    assert g.view.loaded and g.phase_t > before[1]


def test_the_next_level_is_ready_ahead_and_old_ones_go(engine):
    g = _open(engine, 0)
    kit = g.view.kit
    kit.ahead.threaded = True                               # as in a window
    try:
        for i in range(7):
            g.load_level(i)
            end = time.monotonic() + 60
            while not (g.view.loaded and g.view.shown == i and kit.sent(i + 1)):
                assert time.monotonic() < end, "it is still not there"
                time.sleep(0.02)                            # the time is for the thread that makes it
                engine.step(1, 1 / 60)
            lakes = {n[1] for n in kit.ahead._items if n[0] == "level"}
            assert {i, i + 1} <= lakes and len(lakes) <= view3d.KEEP
        g.load_level(7)
        assert g.view.loaded, "no wait at all for the next one"
        assert lakes <= set(kit._recent) and all(not kit.sent(n) for n in range(24) if n not in kit._recent)
    finally:
        kit.ahead.threaded = False


def test_sweeping_over_the_cards_lays_out_nothing(engine):
    g = _open(engine, cleared=23)
    asked = []
    real = g.view.kit.ask
    g.view.kit.ask = lambda i, first=False: asked.append(i) or real(i, first)
    try:
        engine.step(20)
        asked.clear()
        for i in (3, 5, 9, 1):
            g.sel = i
            engine.step(3)
        assert not asked
        engine.step(12)
        assert set(asked) == {1}
    finally:
        del g.view.kit.ask


# ---------------------------------------------------------------- the level select
def test_a_locked_level_stays_shut_and_is_never_laid_out(engine):
    g = _open(engine, cleared=2)
    asked = []
    real = g.view.kit.ask
    g.view.kit.ask = lambda i, first=False: asked.append(i) or real(i, first)
    try:
        _pressed(engine, g._card_rect(9))
        assert g.screen == "select" and g.sel == 9 and g.toast_t > 0 and g.view.menu.refused[0] == 9
        engine.step(40)
        assert 9 not in asked and g.view.menu.live == 0.0
        engine.step(150)
        assert g.toast_t == 0.0
        _pressed(engine, g.view.menu.play_rect())
        assert g.screen == "select"
        _pressed(engine, g._card_rect(2))
        assert g.screen == "play" and g.idx == 2
    finally:
        del g.view.kit.ask


def test_play_and_the_round_buttons_answer_where_they_are_drawn(engine):
    g = _open(engine, cleared=5)
    g.sel = 4
    engine.step(2)
    _pressed(engine, g.view.menu.play_rect())
    assert g.screen == "play" and g.idx == 4
    _until(engine, lambda: g.phase == "idle")
    for key, d in (("up", rules.UP), ("right", rules.RIGHT)):
        if rules.step(g.level, g.state, d, 0) and not rules.step(g.level, g.state, d, 0).fell:
            _pressed(engine, _button(g, key))
            _until(engine, lambda: g.phase == "idle")
            break
    else:
        _pressed(engine, _button(g, "down"))
        _until(engine, lambda: g.phase == "idle")
    assert g.moves == 1
    _pressed(engine, _button(g, "undo"))
    assert g.moves == 0
    k = g.cam_k
    _pressed(engine, _button(g, "rot_r"))
    _pressed(engine, _button(g, "rot_r"))
    _pressed(engine, _button(g, "rot_l"))
    assert g.cam_k == k + 1
    _pressed(engine, _button(g, "hint"))
    assert g.hint is not None
    _pressed(engine, _button(g, "restart"))
    assert g.phase == "drop" and g.hint is None
    _pressed(engine, _button(g, "levels"))
    assert g.screen == "select"


def test_a_tap_on_a_cube_takes_it_over(engine):
    g = _open(engine, 18)
    for cube, d in rules.solve(g.level):
        _go(engine, g, cube, d)
        if g.state[0] == 1:
            break
    engine.step(20)
    for which in (1, 0, 1):
        x, y = g.view.over(g.cubes[which])
        _pressed(engine, pygame.Rect(x - 2, y - 2, 4, 4))
        assert g.active == which
    _pressed(engine, _button(g, "swap"))
    assert g.active == 0


@pytest.mark.parametrize("turn", range(4))
def test_an_arrow_points_the_way_it_rolls_the_block(engine, turn):
    """Whichever way the view is turned: on the screen, the block goes where the arrow under the finger points."""
    g = _open(engine, 5)
    for _ in range(turn):
        g._rotate(1)
    engine.step(60, 1 / 30)
    x, _y, z = g.view.spot(g.level.start, 0.0)
    here = np.array(g.view.screen(x, 0.0, z))
    for key, s in (("up", tb.UP), ("down", tb.DOWN), ("left", tb.LEFT), ("right", tb.RIGHT)):
        dx, dz = rules.DIRS[g._grid_dir(s)]
        way = np.array(g.view.screen(x + dx, 0.0, z - dz)) - here
        a = g.view.hud._way(key)
        assert way @ (math.cos(a), math.sin(a)) / np.linalg.norm(way) > 0.93, key


@pytest.mark.parametrize("ui", SHAPES)
def test_cards_level_and_panel_keep_out_of_each_others_way(ui):
    cards = [menu3d.as_rect(menu3d.card_rect(i, ui)) for i in range(24)]
    panel, play = menu3d.as_rect(menu3d.panel_rect(ui)), menu3d.as_rect(menu3d.play_rect(ui))
    window = pygame.Rect(0, 0, round(ui[0]), round(ui[1]))
    assert all(window.contains(c) for c in cards) and window.contains(panel) and panel.contains(play)
    assert not any(a.colliderect(b) for i, a in enumerate(cards) for b in cards[:i]) and panel.collidelist(cards) < 0
    x, y, wide, high = (v * s for v, s in zip(menu3d.stage(ui), (ui[0], ui[1], ui[0], ui[1]), strict=True))
    assert x - wide / 2 >= cards[5].right and x + wide / 2 <= ui[0] and y + high / 2 <= panel.top + 1


@pytest.mark.parametrize("ui", SHAPES)
def test_the_huds_parts_keep_out_of_each_others_way(engine, monkeypatch, ui):
    g = _open(engine, 18)
    monkeypatch.setattr(g.view, "ui_size", ui)
    rects = {b.key: g._button_rect(b) for b in g.buttons}
    window = pygame.Rect(0, 0, round(ui[0]), round(ui[1]))
    assert all(window.contains(r) for r in rects.values())
    assert not any(rects[a].colliderect(rects[b]) for a, b in itertools.combinations(rects, 2))


@pytest.mark.parametrize("ui", SHAPES)
def test_every_level_stands_beside_the_cards_and_above_the_panel(engine, monkeypatch, ui):
    """However the level select has turned it, the whole of it is in the place kept for it."""
    g = _open(engine)
    v = g.view
    monkeypatch.setattr(v, "ui_size", ui)
    right = max(menu3d.card_rect(i, ui)[0] + menu3d.card_rect(i, ui)[2] for i in range(24))
    top = menu3d.panel_rect(ui)[1]
    for i in (0, 5, 9, 14, 20, 23):
        for v.turned in (-view3d.SWING, 0.0, view3d.SWING):
            v.cam = v.camera(i, 0.0)
            level = LEVELS[i]
            pts = [v.screen(x + dx, 0.0, z + dz) for x, _y, z in (tp.place(level, c) for c in level.tiles) for dx in (-0.5, 0.5) for dz in (-0.5, 0.5)]
            x, y = np.array(pts).T
            assert x.min() > right - 6 and x.max() < ui[0] and y.min() > 0 and y.max() < top + 6, (i, v.turned)
    v.turned = 0.0


def test_there_is_a_picture_of_every_level(engine):
    seen = set()
    for i in range(24):
        picture = pygame.image.load(str(menu3d.FOLDER / f"{i + 1:02d}.jpg"))
        assert picture.get_size() == (1280, 720)
        seen.add(pygame.image.tobytes(pygame.transform.smoothscale(picture, (16, 9)), "RGB"))
    assert len(seen) == 24
    assert "places/block_roll" in (PACKAGE_ROOT / "CREDITS.md").read_text(encoding="utf-8")


def test_the_camera_comes_over_from_the_level_select(engine):
    g = _open(engine, cleared=3)
    v = g.view
    engine.step(80)
    assert v.menu.live > 0 and v.shown == g.sel and v.near == 0.0
    before = np.array(v.cam.position)
    g._start_selected()
    engine.step(2)
    near = np.array(v.cam.position)
    assert 0 < np.linalg.norm(near - before) < 1.5 and not v.lows(v.kit.site(g.idx), {}).any(), "the same level: nothing rises again"
    engine.step(60)
    assert v.near == 1.0 and np.linalg.norm(np.array(v.cam.position) - before) > np.linalg.norm(near - before)


# ---------------------------------------------------------------- what is around the game
def test_the_view_never_touches_the_games_chance(engine):
    g = _open(engine, 18)
    state = random.getstate()
    g.view.event("impact", cells=[g.level.start], power=1.0)
    g.view.event("split", cell=g.level.start)
    for _ in range(4):
        g.view.draw(engine.engine.gfx)
    g.view.kit.site(9)
    assert random.getstate() == state


def test_reduced_motion_keeps_everything_still_but_the_block(engine):
    g = _open(engine, 3)
    engine.settings["reduced_motion"] = True
    try:
        g.load_level(9)
        engine.step(1)
        v = g.view
        assert v.near == 1.0 and not v.lows(v.kit.site(9), {})[[n for n, k in enumerate(v.kit.site(9).board.group) if k == -1]].any()
        _until(engine, lambda: g.phase == "idle")
        engine.step(60)
        eye = np.array(v.cam.position)
        g.shake.add(0.5)
        engine.step(1, 1e-6)
        assert np.allclose(v.cam.position, eye, atol=1e-4) and v.r.time == 0.0
    finally:
        engine.settings["reduced_motion"] = False


def test_every_moment_leaves_something_in_the_air_and_then_it_is_gone(engine):
    g = _open(engine, 18)
    v, fx = g.view, g.view.fx3d
    cell = g.level.start
    moments = [("impact", dict(cells=[cell], power=1.0)), ("split", dict(cell=cell)), ("merge", dict(state=g.state, before=(1, 0, 0, 1, 0, 0))), ("win", {}), ("undo", {})]

    def alive():
        return sum(len(p.alive) for p in (fx.sparks, fx.dust, fx.drops, fx.chips))

    for kind, kw in moments:
        fx.clear()
        v.event(kind, **kw)
        assert alive() > 3, kind
        for _ in range(200):
            fx.update(1 / 60)
        assert not alive() and not fx.flashes and not fx.rings, kind
    fx.clear()
    fx.density, keep = 0.0, fx.density
    v.event("impact", cells=[cell], power=1.0)
    v.event("win")
    assert not alive(), "no particles for those who want none"
    fx.density = keep
    v._fresh()


def test_the_hud_says_what_the_classic_one_does(engine, monkeypatch):
    g = _open(engine, 0)
    said = []
    real = Canvas.text
    monkeypatch.setattr(Canvas, "text", lambda self, text, *a, **k: said.append(text) or real(self, text, *a, **k))

    def now(*words, never=()):
        said.clear()
        engine.step(1)
        assert all(w in said for w in words) and not any(w in said for w in never), (words, said)

    g.input.last_device = "keyboard"
    engine.step(60, 1 / 30)
    now("MEADOW   ·   LEVEL 1", "First Roll", "Not cleared yet", "0", "moves", "Get home", "4 moves", "2 moves, no hint", "Roll", "Turn the view", never=("A", "B"))
    g._undo()
    now("Nothing to undo")
    cube, d = rules.solve(g.level)[0]
    g._queue_dir(d)
    engine.step(1)
    now("1", "move")
    _until(engine, lambda: g.phase == "idle")
    g._show_hint()
    engine.step(20, 1 / 30)
    now("Hint: 1 move to go. The third star is gone until you start again.", never=("Get home", "Turn the view"))
    g = _open(engine, 18, cleared=18)
    for cube, d in rules.solve(g.level):
        _go(engine, g, cube, d)
        if g.state[0] == 1:
            break
    g.input.last_device = "keyboard"
    engine.step(30)
    now("A", "B", "Tab", "NEON   ·   LEVEL 19", never=("Get home",))


def test_the_loading_picture_names_the_level(engine, monkeypatch):
    g = _open(engine)
    said = []
    real = Canvas.text
    monkeypatch.setattr(Canvas, "text", lambda self, text, *a, **k: said.append(text) or real(self, text, *a, **k))
    keep = g.view.kit.warm
    g.view.kit.warm = lambda *_a, **_k: False
    try:
        g.view.kit._sent.discard(12)
        g.load_level(12)
        engine.step(20)
        assert "FROST   ·   LEVEL 13" in said and LEVELS[12].name in said
    finally:
        g.view.kit.warm = keep


# ---------------------------------------------------------------- what is on the screen
def _oklab(rgb) -> np.ndarray:
    """Colours by how they look: lightness and two that say the hue, where equal steps look equally big."""
    c = np.asarray(rgb, float) / 255
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    eye = np.cbrt(c @ np.array([[0.4122, 0.5363, 0.0514], [0.2119, 0.6807, 0.1074], [0.0883, 0.2817, 0.63]]).T)
    return 100 * eye @ np.array([[0.2105, 0.7936, -0.0041], [1.978, -2.4286, 0.4506], [0.0259, 0.7828, -0.8087]]).T


@pytest.mark.parametrize("level", [2, 8, 13, 16, 23])
def test_floors_gaps_and_the_way_home_stand_apart_in_every_place_from_every_side(engine, level):
    g = _open(engine, level, draw=True)
    v, lv, k = g.view, g.level, SIZE[1] / 1080
    steps = np.linspace(-0.4, 0.4, 9)
    around = {(x + dx, z + dz) for x, z in lv.tiles for dx, dz in rules.DIRS} - set(lv.tiles)
    v.show_hud = False
    try:
        for turn in range(4):
            v.r.render = lambda _frame: None
            engine.step(50, 1 / 30)
            del v.r.render
            engine.toasts.items.clear()
            engine.step(1, 1e-6)
            img = _oklab(engine.engine.read())
            x, _y, z = v.spot(lv.start, 0.0)
            block = np.array([v.screen(x, y, z) for y in (0, 1, 2)])

            def patch(cell, y=0.02, block=block, img=img):
                """The colours all over a cell, unless the block is in front of it."""
                x, _y, z = v.spot(cell, 0.0)
                at = np.array([v.screen(x + dx, y, z + dz) for dx in steps for dz in steps])
                at = at[np.linalg.norm(at[:, None] - block, axis=2).min(axis=1) > 75] * k
                at = at[((at >= 0) & (at < SIZE)).all(axis=1)].astype(int)
                return img[at[:, 1], at[:, 0]] if len(at) > 40 else None

            seen = {}
            for cell, (kind, _group) in lv.tiles.items():
                colours = patch(cell)
                if colours is not None and not (kind == rules.NORMAL and cell in lv.cube_spawn):
                    seen.setdefault(kind, []).append(colours)
            seen["gap"] = [c for c in map(patch, sorted(around)) if c is not None]
            plain = np.median(np.concatenate(seen[rules.NORMAL]), axis=0)

            def far(kind, hue=True, seen=seen, plain=plain):
                """How far each cell of a kind is from the plain floor, by its hue alone or with its lightness."""
                return [np.percentile(np.linalg.norm((c - plain)[:, 1 if hue else 0:], axis=1), 75) for c in seen.get(kind, [])]

            usual = np.median(far(rules.NORMAL))
            for kind in (rules.FRAGILE, rules.SOFT, rules.HARD, rules.TELE, rules.GOAL):       # shadows darken a floor, but never tint it like this
                assert min(far(kind), default=99) > 3.5 * usual, (turn, kind)
            assert np.median(far("gap", hue=False)) > 1.05 * np.median(far(rules.NORMAL, hue=False)), turn     # (in Neon it is the lit rims that show them)
            px, py = (np.array(v.screen(x, 1.0, z)) * k).astype(int)
            assert np.linalg.norm(np.median(img[py - 2:py + 3, px - 2:px + 3], axis=(0, 1))[1:] - plain[1:]) > 12, "nothing is as golden as the block"
            g._rotate(1)
    finally:
        v.show_hud = True


def test_the_level_select_draws_the_level_beside_the_cards(engine):
    g = _open(engine, cleared=1, draw=True)
    engine.step(20, 1 / 20)
    engine.toasts.items.clear()
    engine.step(1)
    v = g.view
    assert v.menu.live == 1.0
    img = engine.engine.read().astype(float)
    k = SIZE[1] / 1080
    x, y = (int(q * k) for q in v.screen(*tp.place(LEVELS[g.sel], LEVELS[g.sel].start, 1.0)))
    assert img[y, x, 0] - img[y, x, 2] > 60, "the block stands there"


def test_the_haze_a_level_comes_out_of(engine, monkeypatch):
    g = _open(engine)
    boxes = []
    real = Canvas.rect
    monkeypatch.setattr(Canvas, "rect", lambda self, x, y, w, h, color, *a, **k: boxes.append((w, color)) or real(self, x, y, w, h, color, *a, **k))
    g.load_level(13)
    boxes.clear()
    g.view.draw(engine.engine.gfx)
    w, color = boxes[0]
    assert w == g.view_size[0] and color[3] > 200 and tuple(color[:3]) == tuple(view3d.TempleView.haze(13))
    assert hud3d.VEIL < 0.8, "and it is clear again before the block is down"
