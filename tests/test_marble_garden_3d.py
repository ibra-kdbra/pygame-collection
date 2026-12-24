"""Marble Garden in the engine window: the same game as in the classic one, courses that are ready before you get to
them, a course select that answers where it is drawn, and pictures that agree with the rules."""

import heapq
import math
import random

import numpy as np
import pygame
import pytest

from arcadium.engine.assets import PACKAGE_ROOT
from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.marble_tilt import art3d, effects3d, hud3d, menu3d, view3d
from arcadium.games.marble_tilt import game as mg
from arcadium.games.marble_tilt import surfaces3d as sf
from arcadium.games.marble_tilt.levels import COURSES
from arcadium.games.marble_tilt.physics import R, Marble, centre, touching

from .conftest import close_engine

WAYS = ((1, 0), (-1, 0), (0, 1), (0, -1))
SIZE = (480, 270)


# ---------------------------------------------------------------- somebody to play it
def _ways(course, goal):
    """The next cell on the way to ``goal`` from everywhere: round holes, hedges and toadstools, never up a stream,
    and rather not beside a hole or along the way of a toadstool that walks."""
    near = {(x + dx, z + dz) for x, z in course.holes for dx, dz in WAYS}
    stools = set()
    for x, z, how in course.bumper_defs:
        if not how:
            stools.add((int(x), int(z)))
        far = how.get("amp", 0.0)
        for k in np.linspace(-far, far, 9):
            near.add((int(x + k), int(z)) if how.get("axis") == "x" else (int(x), int(z + k)))
    far, onward, todo = {goal: 0.0}, {}, [(0.0, goal)]
    while todo:
        d, c = heapq.heappop(todo)
        if d > far[c]:
            continue
        for dx, dz in WAYS:
            p = (c[0] - dx, c[1] - dz)
            if course.is_wall(p) or p in course.holes or p in stools:
                continue
            pushes = [w for w in (course.ramps.get(p), course.ramps.get(c), course.pads.get(p), course.pads.get(c)) if w]
            if any(w[0] * dx + w[1] * dz < 0 for w in pushes):
                continue
            step = d + 1.0 + 2.0 * (p in near)
            if step < far.get(p, 1e9):
                far[p], onward[p] = step, c
                heapq.heappush(todo, (step, p))
    return onward


class Pilot:
    """Rolls a marble to its gems and home, as a careful player would: the nearest gem first that cuts off no other."""

    def __init__(self, course, gems=True):
        self.course, self.gems, self.goal = course, gems, None
        self.maps = {c: _ways(course, c) for c in (*course.gems, course.exit)}

    def _far(self, cell, goal):
        n = 0
        while cell != goal:
            cell = self.maps[goal].get(cell)
            n += 1
            if cell is None:
                return None
        return n

    def lean(self, mb):
        cell, end = (int(mb.x), int(mb.z)), self.course.exit
        if self.goal is None or (self.goal != end and self.goal not in mb.gems):
            left = [g for g in mb.gems if self._far(cell, g) is not None and self._far(g, end) is not None] if self.gems else []
            free = [g for g in left if all(self._far(g, o) is not None for o in left)]
            self.goal = min(free or left, key=lambda g: (self._far(cell, g), g), default=end)
        on = self.maps[self.goal]
        n = on.get(cell, self.goal)
        ahead = on.get(n, n)
        fast = 3.4 if (ahead[0] - n[0], ahead[1] - n[1]) == (n[0] - cell[0], n[1] - cell[1]) else 1.9
        dx, dz = centre(n)[0] - mb.x, centre(n)[1] - mb.z
        d = max(1e-6, math.hypot(dx, dz))
        x, z = (dx / d * fast - mb.vx) * 0.55, (dz / d * fast - mb.vz) * 0.55
        k = max(1.0, math.hypot(x, z))
        return x / k, z / k


@pytest.mark.parametrize("i", range(len(COURSES)))
def test_every_course_can_be_finished_with_every_gem(i):
    """Three stars are there to be had: all gems in one go, without a fall, with more than a third of the time left."""
    c = COURSES[i]
    mb, pilot, t = Marble(c), Pilot(c), 0.0
    while mb.state != "won" and t < c.time_limit:
        assert not [e for e in mb.step(1 / 60, pilot.lean(mb)) if e[0] == "fall"]
        t += 1 / 60
    assert mb.state == "won" and not mb.gems
    assert mg.stars_for(c.time_limit - t, c.time_limit, mb.collected, len(c.gems)) == 3


# ---------------------------------------------------------------- the classic window
def test_the_classic_window_still_draws_itself(app):
    app.launch(by_id("marble_tilt"), "Courses")
    app.step(3)
    g = app.current_game
    assert g.view is None and not getattr(g, "native", False) and g.view_size == (mg.WIDTH, mg.HEIGHT)
    picture = pygame.Surface((mg.WIDTH, mg.HEIGHT))
    g.draw(picture)
    g.load_course(0)
    app.step(90, 1 / 30)
    assert g.board is not None and g.phase == "ready"
    cell = COURSES[0].gems[0]
    g.marble.x, g.marble.z = centre(cell)
    app.step(1)
    assert g.marble.collected == 1 and g.floaters.items, "it shows its own notes"
    g.draw(picture)


def test_a_course_says_what_is_on_it():
    assert mg.features(COURSES[0]) == "Open lawn and hedges"
    assert mg.features(COURSES[4]) == "Holes, streams"
    assert mg.features(COURSES[11]) == "Holes, bumpers, streams, speed pads, checkpoints"


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    """Thinly planted gardens over an empty country: what is tested here is what happens in them."""
    from arcadium.app import App
    from arcadium.core.storage import Storage

    mp = pytest.MonkeyPatch()
    for name in ("valley", "coast", "woods", "lake", "peaks"):
        mp.setattr(sf, name, lambda *_a: np.full((8, 8, 4), (90, 120, 150, 255), np.uint8))
    mp.setattr(sf, "cloud", lambda *_a: (np.zeros((8, 8)), np.zeros((8, 8))))
    plot = art3d.Plot
    mp.setattr(art3d, "Plot", lambda kit, course, seed=0, thick=0.0: plot(kit, course, seed, 0.12))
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
    a.storage.game("marble_tilt")["seen_help"] = True
    yield a
    close_engine(a)
    mp.undo()


def _open(app, course=None, mode="Courses", cleared=0, draw=False):
    """The game in the engine window, on the course select or on a course. Unless ``draw``, everything but the 3D
    rendering itself takes place."""
    app.settings["reduced_motion"] = False
    if app.current_game is not None:
        app.back_to_hub()
    mg.MarbleGarden._resume = None
    data = app.storage.game_data("marble_tilt")
    data["courses"] = {str(i): {"stars": 2, "time": 20.0 + i, "score": 100} for i in range(cleared)}
    data["last"] = 0
    app.launch(by_id("marble_tilt"), mode)
    g = app.current_game
    r = g.view.r
    r.__dict__.pop("render", None)
    if not draw:
        r.render = lambda _frame: None
    if course is not None and (mode == "Courses" or course):
        g.ta_idx = course
        g.load_course(course)
    app.step(2)
    if draw:
        app.step(16, 1 / 20)                                # until the window has faded in, and the marble is down
    app.toasts.items.clear()
    return g


def _put(g, x, z, vx=0.0, vz=0.0):
    mb = g.marble
    mb.x, mb.z, mb.vx, mb.vz = x, z, vx, vz
    g.view.at = (x, z)


def _until(app, met, most=400, step=1 / 30):
    for _ in range(most):
        if met():
            return
        app.step(1, step)
    raise AssertionError("it never happened")


def _pressed(app, rect):
    """A click in the middle of ``rect`` (interface pixels)."""
    k = app.engine.window_size[1] / 1080
    pos = (round(rect.centerx * k), round(rect.centery * k))
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(1, 1), buttons=(0, 0, 0), touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=False))
    app.step(1)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=False))
    app.step(1)


def _state(g):
    mb = g.marble
    return (g.idx, g.phase, round(g.time_left, 9), g.falls, round(mb.x, 9), round(mb.z, 9), round(mb.vx, 9), round(mb.vz, 9), mb.collected,
            sorted(mb.flags_seen), [round(b.x, 9) for b in mb.bumpers])


@pytest.mark.parametrize(("mode", "course"), [("Courses", 3), ("Courses", 7), ("Courses", 11), ("Time Attack", 0)])
def test_both_windows_play_the_same_game(app, engine, mode, course):
    """The same hand on the same course gives the same run, to the last decimal. (What follows the cup takes longer in
    the engine window: the stars are awarded one by one.)"""
    runs = []
    for a in (app, engine):
        if a is engine:
            g = _open(a, course, mode)
        else:
            a.launch(by_id("marble_tilt"), mode)
            g = a.current_game
            g.load_course(course)
            a.step(2)
        pilots = {}

        def hand(g=g, pilots=pilots):
            if g.phase not in ("ready", "run"):
                return 0.0, 0.0
            return pilots.setdefault(id(g.marble), Pilot(g.course)).lean(g.marble)

        g._read_input = hand
        of, name = (g.view, "shoot") if a is engine else (g, "draw")
        real, count = getattr(of, name), iter(range(10 ** 6))
        setattr(of, name, lambda *w, real=real, count=count: None if next(count) % 10 else real(*w))    # every tenth picture is enough
        seen = []
        for _ in range(60):
            a.step(10, 1 / 30)
            seen.append(_state(g))
            if a.current_game is not a.top or (g.phase == "win" and mode == "Courses"):
                break
        runs.append(seen)
    assert runs[0] == runs[1]
    assert runs[0][-1][8] or mode == "Time Attack"
    if mode == "Time Attack":
        assert runs[0][-1][0] == 1, "and on to the second course"


def test_time_attack_from_the_first_course_to_the_last(engine):
    g = _open(engine, mode="Time Attack")
    seen = []
    while not g.over:
        seen.append(g.idx)
        assert g.view.loaded and g.view.shown == g.idx
        _until(engine, lambda: g.phase == "ready")
        g.phase = "run"
        x, z = centre(g.course.exit)
        _put(g, x, z)
        engine.step(1)
        assert g.phase == "win"
        _until(engine, lambda n=g.idx: g.over or g.idx != n, step=1 / 20)
    assert seen == list(range(12))
    _until(engine, lambda: engine.top is not g)
    assert engine.storage.best("marble_tilt", "Time Attack")


def test_a_course_from_the_select_to_the_stars(engine):
    """Choose it, clear it, and it is saved; the next opens from the results, and Retry comes back to the same one."""
    g = _open(engine)
    assert g.screen == "select" and g.native and g.particles.limit == 0 and g.view_size == engine.engine.gfx.ui_size
    _pressed(engine, g._card_rect(0))
    assert g.screen == "play" and g.idx == 0
    pilot = Pilot(g.course)
    g._read_input = lambda: pilot.lean(g.marble) if g.phase in ("ready", "run") else (0.0, 0.0)
    _until(engine, lambda: g.over, 900)
    del g._read_input
    assert engine.storage.game_data("marble_tilt")["courses"]["0"]["stars"] == 3
    _until(engine, lambda: engine.top is not g)
    g._next(1)
    assert g.idx == 1 and g._unlocked(1)
    engine.launch(by_id("marble_tilt"), "Courses")
    assert engine.current_game is not g and engine.current_game.idx == 1 and engine.current_game.screen == "play"


# ---------------------------------------------------------------- ready before you get there
def test_the_clock_waits_until_the_garden_shows(engine):
    g = _open(engine, 2)
    g.view.loaded, keep = False, g.view.kit.warm
    before = (g.phase, g.phase_t)
    g.view.kit.warm = lambda *_a, **_k: False
    try:
        engine.step(30)                                     # the loading picture
        assert (g.phase, g.phase_t) == before and g.time_left == g.limit
    finally:
        g.view.kit.warm = keep
    engine.step(3)
    assert g.view.loaded and g.phase_t > before[1]


def test_the_next_course_is_ready_ahead_and_old_ones_go(engine):
    g = _open(engine, 0)
    kit = g.view.kit
    kit.ahead.threaded = True                               # as in a window
    try:
        for i in range(6):
            g.load_course(i)
            _until(engine, lambda n=i: g.view.loaded and g.view.shown == n, 3000, 1 / 60)
            _until(engine, lambda n=i: kit.sent(n + 1), 3000, 1 / 60)
            plots = {n[1] for n in kit.ahead._items if n[0] == "course"}
            assert {i, i + 1} <= plots and len(plots) <= view3d.KEEP
        g.load_course(6)
        assert g.view.loaded, "no wait at all for the next one"
        assert plots <= set(kit._recent) and all(not kit.sent(n) for n in range(12) if n not in kit._recent)
    finally:
        kit.ahead.threaded = False


def test_a_new_gardens_light_is_not_worked_out_while_you_roll(engine):
    g = _open(engine, 2)                                    # the last course of its garden
    kit = g.view.kit
    kit.forget(3)
    lost = kit._envs.pop("dusk", None)
    kit.ahead.threaded = True
    try:
        g.phase = "run"
        _until(engine, lambda: kit.ahead.ready(("course", 3)), 3000, 1 / 60)
        engine.step(120)
        assert "dusk" not in kit._envs and not kit.sent(3)
        g.phase = "fall"
        _until(engine, lambda: kit.sent(3))
        assert "dusk" in kit._envs
    finally:
        kit.ahead.threaded = False
        if lost is not None:
            lost.release()


def test_time_attack_waits_behind_the_clouds_for_a_course_that_is_late(engine):
    g = _open(engine, mode="Time Attack")
    real, late = g.view.ready_for, [True]
    g.view.ready_for = lambda i: not late[0] and real(i)
    _until(engine, lambda: g.phase == "ready")
    g.phase = "run"
    _put(g, *centre(g.course.exit))
    _until(engine, lambda: g.phase == "next")
    engine.step(150)
    assert g.phase == "next" and g.idx == 0 and g.phase_t == pytest.approx(mg.NEXT_AFTER, abs=0.02)
    late[0] = False
    engine.step(2)
    assert g.idx == 1 and g.phase == "intro"


def test_sweeping_over_the_cards_plants_nothing(engine):
    g = _open(engine, cleared=11)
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


# ---------------------------------------------------------------- the course select
def test_a_locked_course_stays_shut_and_is_never_planted(engine):
    g = _open(engine, cleared=2)
    asked = []
    real = g.view.kit.ask
    g.view.kit.ask = lambda i, first=False: asked.append(i) or real(i, first)
    try:
        _pressed(engine, g._card_rect(6))
        assert g.screen == "select" and g.sel == 6 and g.toast and g.view.menu.refused[0] == 6
        engine.step(40)
        assert 6 not in asked and g.view.menu.live == 0.0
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
    engine.step(60)
    mb = g.marble
    _pressed(engine, g._button_rect(g.buttons[0]))
    assert g.idx == 4 and g.marble is not mb and g.drag is None
    _pressed(engine, g._button_rect(g.buttons[1]))
    assert g.screen == "select"
    g = _open(engine, mode="Time Attack")
    assert [b.key for b in g._active_buttons()] == ["restart"]


@pytest.mark.parametrize("ui", [(1920.0, 1080.0), (1728.0, 1080.0), (1440.0, 1080.0), (2560.0, 1080.0), (3840.0, 1080.0)])
def test_cards_garden_and_panel_keep_out_of_each_others_way(ui):
    cards = [menu3d.as_rect(menu3d.card_rect(i, ui)) for i in range(12)]
    panel, play = menu3d.as_rect(menu3d.panel_rect(ui)), menu3d.as_rect(menu3d.play_rect(ui))
    window = pygame.Rect(0, 0, round(ui[0]), round(ui[1]))
    assert all(window.contains(c) for c in cards) and window.contains(panel) and panel.contains(play)
    assert not any(a.colliderect(b) for i, a in enumerate(cards) for b in cards[:i]) and panel.collidelist(cards) < 0
    x, y, wide, high = menu3d.stage(ui)
    k = min(ui[0], 1920.0) / 1280
    left, right = x / 1280 * ui[0] - wide * k / 2, x / 1280 * ui[0] + wide * k / 2
    assert left > cards[3].right and right <= panel.right + 1 and (y + high / 2) * 1.5 < panel.top


@pytest.mark.parametrize("ui", [(1920.0, 1080.0), (1440.0, 1080.0), (2560.0, 1080.0)])
def test_the_picture_that_stands_in_shows_the_whole_garden(engine, monkeypatch, ui):
    menu = _open(engine).view.menu
    monkeypatch.setattr(menu3d.Menu, "stage", lambda self: menu3d.stage(ui))
    seen = {}

    class Sheet:
        def image(self, art, *at, src, **k):
            seen["src"] = src

    menu.picture(Sheet(), 4, *ui)
    u0, v0, u1, v1 = seen["src"]
    x, y, w, h = menu3d.STAGE
    assert 0 <= u0 < (x - w / 2) / 1280 and (x + w / 2) / 1280 < u1 <= 1.0001
    assert 0 <= v0 < (y - h / 2) / 720 and (y + h / 2) / 720 < v1 <= 1.0001
    assert (u1 - u0) * 1280 / ((v1 - v0) * 720) == pytest.approx(ui[0] / ui[1], abs=0.01), "and not stretched"


def test_there_is_a_picture_of_every_course(engine):
    for i in range(12):
        picture = pygame.image.load(str(menu3d.FOLDER / f"{i + 1:02d}.jpg"))
        assert picture.get_size() == (1280, 720)
    assert "places/marble_tilt" in (PACKAGE_ROOT / "CREDITS.md").read_text(encoding="utf-8")


# ---------------------------------------------------------------- the picture agrees with the game
def test_the_marble_shows_where_the_game_has_it(engine, monkeypatch):
    g = _open(engine, 7)
    seen = {}
    real = art3d.Plot if isinstance(art3d.Plot, type) else type(g.view.kit.plot(7))
    draw = real.draw
    monkeypatch.setattr(real, "draw", lambda self, r, board, t=0.0, **k: seen.update(k, board=board) or draw(self, r, board, t, **k))
    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    c, mb = g.course, g.marble
    for x, z in ((2.4, 3.6), (5.5, 4.4), (12.5, 5.5)):
        _put(g, x, z)
        engine.step(1, 1e-6)
        where = seen["marble"][0]
        assert where[0, 3] == pytest.approx(mb.x - c.w / 2, abs=1e-3) and where[2, 3] == pytest.approx(mb.z - c.h / 2, abs=1e-3)
        at = g.view.screen(mb.x, mb.z, R)
        assert 0 < at[0] < g.view_size[0] and 0 < at[1] < g.view_size[1]
    # gems that are left, and one on its way out
    g.phase = "run"
    cell = next(iter(sorted(mb.gems)))
    _put(g, *centre(cell))
    engine.step(2)
    assert cell not in seen["gems"] and 0 < seen["taken"][cell] < 1
    engine.step(30)
    assert cell not in seen["taken"]
    # and over a hole it goes down through it, further and further
    mb.grace = 0.0
    _put(g, *centre(sorted(c.holes)[0]))
    engine.step(2)
    deep = []
    while mb.state == "falling" and mb.fall_t < 0.6:
        engine.step(1)
        deep.append(seen["marble"][0][1, 3])
    assert deep[-1] < -1.5 and all(b < a for a, b in zip(deep, deep[1:], strict=False))


def test_the_marble_turns_by_as_much_as_it_rolls(engine):
    g = _open(engine, 0)
    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    v = g.view
    v.turn = np.eye(4)
    _put(g, 2.0, 5.5, 4.0, 0.0)
    x = g.marble.x
    engine.step(20)
    rolled = (g.marble.x - x) / R
    top = v.turn[:3, 1]                                     # what was on top has gone forward and down
    a = math.atan2(top[0], top[1]) % math.tau
    assert a == pytest.approx(rolled % math.tau, abs=0.05) and abs(top[2]) < 0.02
    assert np.allclose(v.turn[:3, :3] @ v.turn[:3, :3].T, np.eye(3), atol=1e-6)


def test_a_restart_swings_level_and_a_new_course_comes_up_from_below(engine):
    g = _open(engine, 1)
    v = g.view
    engine.step(60)
    assert v.board[1, 3] == pytest.approx(0.0, abs=0.15)
    g.marble.tilt = [0.9, -0.6]
    engine.step(1)
    before = v.tilt
    g._restart_course()
    engine.step(1)
    assert v.board[1, 3] == pytest.approx(0.0, abs=0.15) and 0.5 < v.tilt[0] < before[0], "it is the same garden: no clouds, and no jump"
    engine.step(60)
    assert abs(v.tilt[0]) < 0.02
    g.load_course(5)
    engine.step(1)
    assert v.board[1, 3] < -3
    engine.step(60)
    assert v.board[1, 3] == pytest.approx(0.0, abs=0.15)


def test_the_camera_comes_over_from_the_course_select(engine):
    g = _open(engine, cleared=3)
    v = g.view
    engine.step(40)
    side = v.cam.position[0]
    assert v.menu.live > 0 and side < -1, "beside the cards"
    g._start_selected()
    engine.step(2)
    assert side < v.cam.position[0] < side * 0.8 and v.board[1, 3] == pytest.approx(0.0, abs=0.15)
    engine.step(60)
    assert v.cam.position[0] == pytest.approx(0.0, abs=1e-6)


def test_the_view_never_touches_the_games_chance(engine):
    g = _open(engine, 7)
    engine.step(30)
    g.view.event("gem", cell=g.course.gems[0])
    g.view.event("exit")
    state = random.getstate()
    for _ in range(4):
        g.view.draw(engine.engine.gfx)
    g.view.kit.plot(8)
    assert random.getstate() == state


def test_reduced_motion_keeps_the_garden_still_but_for_your_tilt(engine):
    g = _open(engine, 3)
    engine.settings["reduced_motion"] = True
    try:
        g.load_course(5)
        engine.step(1)
        v = g.view
        assert v.board[1, 3] == 0.0 and v.near == 1.0
        g.shake.add(0.5)
        g.marble.tilt = [0.8, 0.0]
        engine.step(1)
        assert v.cam.position[0] == pytest.approx(0.0, abs=1e-9) and v.tilt[0] > 0.5
        assert v.r.time == 0.0
        _put(g, *centre(g.course.gems[0]))
        engine.step(3)
        assert not v.taken
    finally:
        engine.settings["reduced_motion"] = False


def test_what_the_garden_adds_of_its_own_stays_small(engine):
    """The marble is drawn where the game has it: the garden's weight moves the picture by a few pixels at most, never
    by as much as would hide a hole."""
    g = _open(engine, 2)
    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    v, most = g.view, 0.0
    for k in range(160):
        side = 1.0 if (k // 20) % 2 else -1.0
        g._read_input = lambda side=side: (side, 0.6 * side)
        _put(g, 2.5, 4.5)
        engine.step(1, 1 / 30)
        x, y = v.screen(15.5, 8.5)
        still = v.cam, v.board
        v.board = art3d.lean(g.marble.tilt[0] * art3d.TILT, g.marble.tilt[1] * art3d.TILT)
        x0, y0 = v.screen(15.5, 8.5)
        v.cam, v.board = still
        if not any(v.left_over):
            most = max(most, math.hypot(x - x0, y - y0))
    assert 2.0 < most < 22.0, "of 1920, in the corner that swings furthest"


def test_the_grass_is_told_where_the_marble_rolled_and_how_the_wind_blows(engine):
    g = _open(engine, 1)
    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    v = g.view
    assert not v.trail.down[:, 5 * v.trail.FINE:].any() and v.r.tread[0] is v.trail.tex and v.r.tread[1] == (-8.0, -4.5, 16.0, 9.0)
    assert v.r.wind == art3d.LOOKS["meadow"].wind and v.kit.plot(1).kit.grass.sway > 0
    _put(g, 6.0, 5.5, 4.0, 0.0)
    engine.step(10, 1 / 60)
    row = v.trail.down[55]
    assert row[61:65].min() > 0.8 and row[90:].max() == 0.0
    tex = v.trail.tex
    g.load_course(4)
    engine.step(2)
    assert v.trail.tex is not tex and not v.trail.down[:, 20:].any(), "another garden, other grass"
    engine.settings["reduced_motion"] = True
    try:
        engine.step(1)
        assert v.r.wind == (0.0, 0.0) and v.r.lean == (0.0, 0.0) and not v.life.flock
    finally:
        engine.settings["reduced_motion"] = False
    app_view = v
    engine.back_to_hub()
    assert app_view.trail is None and app_view.r.tread is None, "nothing is left behind for the next game"


def test_the_cup_calls_when_every_gem_is_home(engine):
    g = _open(engine, 0)
    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    v = g.view
    assert v.home == 0.0
    plot = v.kit.plot(0)
    dim = max(light.intensity for light in plot.lights(np.eye(4), 1.0))
    g.marble.gems.clear()
    engine.step(60)
    assert v.home > 0.95
    assert max(light.intensity for light in plot.lights(np.eye(4), 1.0, v.home)) > 2 * dim


# ---------------------------------------------------------------- moments
def test_every_moment_leaves_something_in_the_air(engine):
    g = _open(engine, 11)
    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    fx, c = g.view.fx3d, g.course
    moments = [("gem", dict(cell=c.gems[0])), ("flag", dict(cell=c.flags[0])), ("pad", dict(cell=next(iter(c.pads)))), ("bump", dict(at=(g.marble.bumpers[0].x, g.marble.bumpers[0].z))),
               ("fall", dict(cell=next(iter(c.holes)))), ("exit", {})]
    for kind, kw in moments:
        fx.clear()
        g.view.event(kind, **kw)
        assert len(fx.sparks.alive) + len(fx.leaves.alive) > 4, kind
        assert bool(fx.flashes) == (kind not in ("bump", "fall")), kind
        for _ in range(150):
            fx.update(1 / 60)
        assert not fx.flashes and not len(fx.sparks.alive) and not len(fx.leaves.alive), "and then it is gone"
    fx.clear()
    fx.density = 0.0
    g.view.event("gem", cell=c.gems[0])
    assert fx.flashes and not len(fx.sparks.alive) + len(fx.leaves.alive), "no particles for those who want none"


def test_a_hedge_loses_leaves_and_a_wall_only_dust():
    c = COURSES[1]                                          # a hedge at (4, 0), the wall all round
    x, _z, hedge = touching(c, 4 - R, 0.5)
    assert hedge and x == pytest.approx(4.0)
    x, _z, hedge = touching(c, R, 4.5)
    assert not hedge and x == pytest.approx(0.0)
    assert touching(c, 2.5, 4.5) is None
    fx = effects3d.Effects(1)
    fx.hit((0, 0.2, 0), 7.0, ((40, 90, 40),))
    leaves = len(fx.leaves.alive)
    fx.clear()
    fx.hit((0, 0.2, 0), 7.0, None)
    assert 0 < len(fx.leaves.alive) < leaves


def test_toadstools_are_pushed_the_way_the_marble_came(engine):
    g = _open(engine, 3)
    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    b = g.marble.bumpers[0]
    _put(g, b.x - 0.9, b.z, 5.0, 0.0)
    _until(engine, lambda: b.hit > 0.5, step=1 / 60)
    x, z = g.view.swing.pushed[0]
    assert x == pytest.approx(1.0, abs=0.02) and abs(z) < 0.1


def test_the_hud_says_what_the_classic_one_does(engine, monkeypatch):
    g = _open(engine, 7)
    said = []
    real = Canvas.text
    monkeypatch.setattr(Canvas, "text", lambda self, text, *a, **k: said.append(text) or real(self, text, *a, **k))

    def now(*words):
        said.clear()
        engine.step(1)
        assert all(w in said for w in words), (words, said)

    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    engine.step(40)
    now("COURSE 8   ·   ORCHARD", "Checkpoint Run", "Not cleared yet", "0 OF 6 GEMS", "Reach the cup", "22.8 s left", "All 6 gems", "The clock starts when you tilt",
        "Fall after this, and you start here")
    for device, words in (("keyboard", ("Arrows", "WASD", "L", "R")), ("touch", ("Drag", "Tilt: further leans more")), ("gamepad", ("Left stick", "Y", "View"))):
        g.input.last_device = device
        engine.step(20)
        now(*words)
    g.phase = "run"
    _put(g, *centre(g.course.gems[0]))
    engine.step(1)
    now("+1.5 s")
    engine.step(20, 1 / 20)
    now("1 OF 6 GEMS")
    _put(g, *centre(g.course.flags[0]))
    engine.step(1)
    now("Checkpoint")
    g.marble.grace = 0.0
    _put(g, *centre(sorted(g.course.holes)[0]))
    engine.step(1)
    now("-4 s")
    _until(engine, lambda: g.phase == "run")
    g.time_left = 0.01
    engine.step(1)
    _until(engine, lambda: g.phase_t > 0.8)
    now("Time's up", "1 of 6 gems      1 fall")
    g.load_course(0)
    engine.step(40)
    g.phase = "run"
    _put(g, *centre(g.course.exit))
    engine.step(1)
    _until(engine, lambda: g.win_t > 2.4)
    now("Nice roll", "3 more gems for the third star.", "Home", "0 of 3 gems", "All needed", "New best")
    g = _open(engine, 1, mode="Time Attack")
    now("COURSE 2 OF 12")
    g.phase = "run"
    _put(g, *centre(g.course.exit))
    _until(engine, lambda: g.phase == "next")
    now("Hedge Bend clear", "This course", "Total")


def test_dragging_shows_where_you_took_hold(engine):
    g = _open(engine, 0)
    _until(engine, lambda: g.phase == "ready" and g.drop_y == 0)
    k = engine.engine.window_size[1] / 1080
    at = (round(900 * k), round(600 * k))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=at, button=1, touch=False))
    engine.step(1)
    (x, y), reach = g.drag
    assert abs(x - 900) < 5 and abs(y - 600) < 5 and reach == pytest.approx(165)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=at, button=1, touch=False))
    engine.step(1)
    assert g.drag is None


# ---------------------------------------------------------------- what is on the screen
@pytest.mark.parametrize("course", [0, 3, 6, 8, 11])
def test_the_marble_and_the_gems_stand_out_in_every_garden(engine, course):
    g = _open(engine, course, draw=True)
    v = g.view
    v.show_hud = False
    try:
        _until(engine, lambda: g.phase == "ready" and g.drop_y == 0, step=1 / 20)
        g.phase = "run"
        c = g.course
        spot = next(q for q in ((x, z) for z in range(3, c.h - 1) for x in range(2, c.w - 1)) if v._grass_at(q, 1))
        _put(g, *centre(spot))
        engine.step(1, 1e-6)
        img = engine.engine.read().astype(float)
        k = SIZE[1] / 1080

        def colour(x, z, y, r=2):
            px, py = (int(q * k) for q in v.screen(x, z, y))
            return img[py - r:py + r + 1, px - r:px + r + 1].mean(axis=(0, 1))

        x, z = centre(spot)
        lawn = np.mean([colour(x + dx, z + dz, 0.0) for dx, dz in ((-1, 0), (1, 0), (0, 1))], axis=0)
        ball = colour(x, z, R)
        assert ball[0] - ball[1] > lawn[0] - lawn[1] + 60, "red on every lawn"
        gem = colour(*centre(c.gems[0]), 0.36)
        gx, gz = centre(c.gems[0])
        beside = np.mean([colour(gx + dx, gz + dz, 0.0) for dx, dz in ((-1, 0), (1, 0)) if v._grass_at((c.gems[0][0] + dx, c.gems[0][1] + dz))] or [lawn], axis=0)
        assert np.abs(gem - beside).max() > 40 and gem[2] > beside[2]
    finally:
        v.show_hud = True


def test_the_course_select_draws_the_garden_beside_the_cards(engine):
    g = _open(engine, cleared=4, draw=True)
    engine.step(8, 1 / 20)
    engine.toasts.items.clear()
    engine.step(1)
    img = engine.engine.read().astype(float)
    k = SIZE[1] / 1080
    x, y, w, _h = (int(q * k) for q in menu3d.panel_rect(g.view_size))
    lawn = img[int(y * 0.45):int(y * 0.75), x + w // 3:x + 2 * w // 3].mean(axis=(0, 1))
    assert lawn[1] > lawn[0] + 15 and lawn[1] > lawn[2] + 25


def test_the_haze_covers_a_change_of_courses(engine):
    g = _open(engine, 0)
    boxes = []
    real = Canvas.rect
    g.phase, g.banner = "next", ("First Lawn", 9.0)
    keep, Canvas.rect = real, lambda self, x, y, w, h, color, *a, **k: boxes.append((w, color)) or real(self, x, y, w, h, color, *a, **k)
    try:
        g.phase_t = mg.NEXT_AFTER - 0.02
        g.view.draw(engine.engine.gfx)
    finally:
        Canvas.rect = keep
    w, color = boxes[0]
    assert w == g.view_size[0] and color[3] > 245 and color[:3] == view3d.GardenView.haze(0)
    assert hud3d.VEIL < mg.INTRO, "and it is clear again before you may tilt"
