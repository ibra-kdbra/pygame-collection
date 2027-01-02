"""What Serpent says: before a run, during it only what is needed, and after it the truth about how it ended. And none of it on the floor."""

import itertools
import math
import random
import sys
from pathlib import Path

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.serpent import art3d, fruit3d, hud3d, serpent3d, story, view3d
from arcadium.games.serpent import game as R
from arcadium.games.serpent.layouts import COLS, LAYOUTS, ROWS
from arcadium.shell import lights

from .test_serpent_3d import _finger, _key, _open
from .test_serpent_3d import engine as engine  # noqa: PLC0414 - the engine window is the same one

INFO = by_id("serpent")
MODES = ("Classic", "Wrap", "Maze")
SIZES = ((600.0, 1080.0), (810.0, 1080.0), (1080.0, 1080.0), (1240.0, 1080.0), (1440.0, 1080.0), (1600.0, 1080.0), (1728.0, 1080.0), (1920.0, 1080.0), (2560.0, 1080.0))


@pytest.fixture(scope="module")
def tools():
    path = str(Path(__file__).resolve().parents[1] / "tools")
    sys.path.insert(0, path)
    try:
        import serpent_shots

        yield serpent_shots
    finally:
        sys.path.remove(path)


@pytest.fixture(autouse=True)
def _as_it_was(request):
    yield
    if "engine" in request.fixturenames:
        a = request.getfixturevalue("engine")
        a.settings["reduced_motion"] = False
        entry = a.storage.game("serpent")
        entry.get("data", {}).pop("taught", None)
        for mode in MODES:
            entry.pop(f"best:{mode}", None)
        a.toasts.items.clear()


def _run(app, mode="Classic", body=None, direction=(1, 0), best=None):
    """A run in the classic window, with the serpent on these cells."""
    if best is not None:
        app.storage.game("serpent")[f"best:{mode}"] = best
    app.launch(INFO, mode, replace=app.current_game is not None)
    g = app.current_game
    g.items.clear()
    g._begin((1, 0))
    g.obstacles = frozenset()
    if body:
        g.body, g.dir = list(body), direction
        g.h_old, g.t_old = g.body[1], g.body[-1]
        g.left.clear()
    return g


def _touch(engine, at):
    """A tap as it comes from a real screen: the finger, and the mouse that the system makes of it."""
    pos = at[0] * engine.engine.window_size[0], at[1] * engine.engine.window_size[1]
    for finger, mouse in ((pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN), (pygame.FINGERUP, pygame.MOUSEBUTTONUP)):
        _finger(finger, *at)
        pygame.event.post(pygame.event.Event(mouse, pos=pos, button=1, touch=True))
        engine.step(2, 1 / 120)


# ---------------------------------------------------------------- what the run says about itself
RING = [(12, 8), (13, 8), (13, 7), (14, 7), (15, 7), (16, 7), (16, 8), (16, 9), (16, 10), (15, 10), (14, 10), (13, 10), (12, 10), (11, 10), (11, 9), (11, 8), (11, 7), (11, 6), (12, 6), (13, 6), (13, 5), (14, 5), (15, 5)]


def test_which_ways_were_still_open(app):
    g = _run(app, body=[(COLS - 1, 9), (COLS - 2, 9), (COLS - 3, 9)])
    assert {d for d, _n in story.ways(g)} == {(0, 1), (0, -1)}, "not through the edge, and not back"
    g.obstacles = frozenset({(COLS - 1, 8)})
    assert [d for d, _n in story.ways(g)] == [(0, 1)]
    g = _run(app, "Wrap", [(COLS - 1, 9), (COLS - 2, 9), (COLS - 3, 9)])
    assert (1, 0) in {d for d, _n in story.ways(g)}, "here there is no edge"
    app.back_to_hub()


def test_a_way_into_a_corner_is_no_way_out(app):
    g = _run(app, body=RING, direction=(-1, 0))
    g.hit = (11, 8), "body"
    (way, cells), *more = story.ways(g)
    assert way == (0, 1) and cells < len(g.body) and not [c for _d, c in more if c > cells]
    words, points_at = story.advice(g)
    assert "no way out" in words and points_at is None
    # the same place, but the tip of its tail is beside it: that moves away, and lets it out
    g.body = RING[:14] + [(11, 9)]
    g.hit = (11, 8), "wall"
    assert max(c for _d, c in story.ways(g)) >= min(story.ENOUGH, len(g.body) + 2)
    app.back_to_hub()


def test_the_advice_is_true(app, tools):
    """Thousands of endings: the way that is pointed at could really be taken, and who is told that there was none really had none."""
    dice, seen, g = random.Random(3), {}, _run(app)
    for n in range(900):
        mode = MODES[n % 3]
        g.wrap, g.maze, g.mode_name = mode == "Wrap", mode == "Maze", mode
        long = dice.choice((3, 5, 9, 20, 45, 90))
        body = [(dice.randrange(COLS), dice.randrange(ROWS))]
        while len(body) < long:                                   # (from its tail to its head, without looking ahead much)
            free = [c for d in story.SIDES if (c := story.beside(g, body[-1], d)) is not None and c not in body]
            if not free:
                break
            body.append(dice.choice(free))
        if len(body) < 3:
            continue
        g.body = body[::-1]
        g.obstacles = frozenset(c for c in LAYOUTS[n % len(LAYOUTS)] if c not in g.body) if g.maze else frozenset()
        g.items.clear()
        g.grow, g.eaten, g.wasted, g.best_streak, g.run_time, g.set_at = 0, dice.choice((2, 30)), dice.choice((0, 0, 2)), dice.choice((2, 5)), 50.0, dice.choice((-9.0, 49.5))
        ends = [d for d in story.SIDES if setattr(g, "dir", d) or (g.ahead()[1] and story.beside(g, g.body[0], d) != g.body[1])]
        if not ends:
            continue
        g.dir = dice.choice(ends)
        g.hit = g.ahead()
        words, way = story.advice(g)
        seen[words.split()[0]] = seen.get(words.split()[0], 0) + 1
        if way is not None:
            assert way != g.dir and story.SIDES[way] in words
            g.dir = way
            assert g.ahead()[1] == "", "one could really go there"
            g._step()
            assert not g.dying
            assert tools.find(g) is not None or len(g.body) > 80
        elif words.startswith("There was no way"):
            for d in story.SIDES:
                g.dir = d
                c, hit = g.ahead()
                assert hit or c == g.body[1] or story.room(g, c) < min(story.ENOUGH, len(g.body) + 2)
    assert {"Turning", "There", "Eat", "2", "New"} <= set(seen), seen
    app.back_to_hub()


def test_the_heading_says_what_it_was(app):
    for hit, words in story.WORDS.items():
        g = _run(app, best=500)
        g.hit, g.score = ((9, 9), hit), 100
        assert story.heading(g) == words
        g.score = 501
        assert story.heading(g) == "New best"
    g = _run(app, "Wrap")
    g.hit, g.score = ((9, 9), "body"), 100
    assert not g.beaten and story.heading(g) == story.WORDS["body"], "a first run has nothing to beat"
    app.back_to_hub()


def test_every_bite_is_remembered(app):
    g = _run(app, body=[(5, 9), (4, 9), (3, 9)])
    for i, kind in enumerate((R.APPLE, R.GOLD, R.SLOW, R.APPLE)):
        g.items.append(R.Item(kind, (6 + i, 9), {R.GOLD: 8.0, R.SLOW: 10.0}.get(kind)))
        g._step()
        g.items.clear()
    assert [(m[0], m[2]) for m in g.meals] == [(R.APPLE, 1), (R.GOLD, 2), (R.SLOW, 0), (R.APPLE, 3)] and sum(m[1] for m in g.meals) == g.score
    g.items.append(R.Item(R.GOLD, (20, 3), 8.0))
    g.items[0].age = 7.99
    app.step(2, 1 / 60)
    assert g.wasted == 1 and not g.items
    app.back_to_hub()


def test_speed_is_only_counted_while_it_grows(app):
    """After the 28th fruit nothing gets faster any more. It used to be said all the same."""
    g = _run(app)
    steps = []
    for n in range(60):
        g.body, g.dir = [(5, 9), (4, 9), (3, 9)], (1, 0)
        g.items[:] = [R.Item(R.APPLE, (6, 9))]
        g.grow = 0
        g._step()
        steps.append((g.speed_level, g.interval()))
        assert g.speed_level == min(R.TOP, 1 + (n + 1) // 4)
    assert steps[-1][0] == R.TOP == 8 and steps[R.FASTEST - 1][1] == steps[-1][1] == R.MIN_STEP < steps[R.FASTEST - 2][1]
    app.back_to_hub()


# ---------------------------------------------------------------- something new is explained, twice
def test_something_new_is_explained_twice_and_never_again(engine):
    for n in range(4):
        g = _open(engine, "Classic", [(12 - i, 9) for i in range(5)], [(R.APPLE, (13, 9))])
        g._spawn_apple = lambda g=g: g.items.append(R.Item(R.APPLE, (20, 9)))
        engine.step(16, 1 / 60)
        assert g.eaten == 1 and (g.lesson is not None) == (n < R.LESSONS), n
        if g.lesson:
            assert g.lesson[0] == "ring" and g.lesson[2] == (20, 9) and g.view.hud.speech()[0] == hud3d.SAID["ring"][0]
            engine.step(int(60 * R.LESSON) + 5, 1 / 60) if n else None
            assert (g.lesson is None) == bool(n) or g.dying
    assert g.data["taught"] == {"ring": R.LESSONS}


def test_what_has_been_understood_isn_t_said_any_longer(engine):
    g = _open(engine, "Classic", [(12 - i, 9) for i in range(5)], [(R.GOLD, (14, 9))])
    g.view.hud.start = 0.0
    g._teach("gold", (14, 9))
    assert g.view.hud.speech()[0] == "A golden fruit"
    engine.step(40, 1 / 60)
    assert g.golds == 1 and (g.lesson is None or g.lesson[0] != "gold")


def test_a_lesson_waits_for_a_trophy_in_its_way(engine):
    g = _open(engine, "Classic", [(12 - i, 9) for i in range(5)])
    hud = g.view.hud
    hud.start = 0.0
    g._teach("gold", (3, 3))
    for size, waits in (((1728.0, 1080.0), True), ((1920.0, 1080.0), False), ((1200.0, 1080.0), False)):
        g.view.ui_size, g.view.cam = size, art3d.camera(size[0] / size[1])
        engine.toasts.items[:] = [("First bite", (255, 255, 255), "trophy", 2.0, 3.0, 1.0, "Trophy unlocked")]
        assert hud.hushed is waits and (hud.speech() is None) is waits
        engine.toasts.items.clear()
        assert not hud.hushed and hud.speech() is not None


def test_the_classic_window_explains_nothing(app):
    g = _run(app, body=[(5, 9), (4, 9), (3, 9)])
    g.items.append(R.Item(R.APPLE, (6, 9)))
    g._step()
    assert g.eaten == 1 and g.lesson is None and "taught" not in g.data
    app.back_to_hub()


# ---------------------------------------------------------------- how it comes out from under the leaves
@pytest.mark.parametrize("mode", MODES)
def test_it_comes_out_from_under_the_leaves(engine, mode):
    g = _open(engine, mode, started=False)
    v = g.view
    v.sight.come, v.sight.rest = 0.0, float(view3d.FAR)
    serpent, xs, highs = v.kit.place(v.key).serpent, [], []
    for _ in range(int(view3d.COME * 60) + 3):
        v.sight.step(g, 1 / 60)
        v.sight.pose(g, serpent)
        assert len(serpent.heads) == 1, "it is in one place only"
        xs.append(serpent.heads[0][0, 3])
        highs.append(serpent.heads[0][1, 3])
    assert xs[0] < -art3d.WIDE - 0.3 and abs(xs[-1] - art3d.at_cell(COLS // 2, 0)[0]) < 1e-6 and all(b >= a - 1e-9 for a, b in itertools.pairwise(xs))
    over = [h for x, h in zip(xs, highs, strict=True) if -art3d.WIDE - 0.15 < x < -art3d.WIDE - 0.05]
    assert not over or (max(over) < 0.0 if mode == "Wrap" else min(over) > 0.6 * art3d.RISE), "over the edge, or through under the rope"


def test_somebody_in_a_hurry_doesn_t_wait(engine):
    """The rules never wait for the picture, and the picture catches up before its first step is done."""
    for d in ((1, 0), (0, -1), (-1, 0), (0, 1)):
        g = _open(engine, "Classic", started=False)
        v = g.view
        v.sight.come, v.sight.rest = 0.1, 14.0
        g._begin(d)
        engine.step(1, 1 / 60)
        assert g.started and g.acc > 0.0 and v.sight.rest < 14.0
        engine.step(13, 1 / 60)
        assert g.steps >= 1 and v.sight.rest < 0.6
        engine.step(12, 1 / 60)
        assert v.sight.rest == 0.0


def test_with_less_motion_it_is_simply_there(engine):
    engine.settings["reduced_motion"] = True
    if engine.current_game is not None:
        engine.back_to_hub()
    engine.launch(INFO, "Classic")
    sight = engine.current_game.view.sight
    assert sight.rest == 0.0 and sight.come >= view3d.COME


def test_climbing_over_the_edge():
    at = np.stack([np.linspace(-6, 6, 200), np.full(200, 9.0)], axis=1)
    high = art3d.climb(at)
    assert abs(high[-1]) < 1e-9 and high[0] < 0.0 and abs(high.max() - art3d.RISE) < 0.004
    inside = at[:, 0] > 0.1
    assert np.abs(high[inside]).max() < 1e-9, "on the floor it lies on the floor"


# ---------------------------------------------------------------- where words are
class Written:
    """Everything that is written in a frame: (text, left, top, right, bottom, how much of it is to be seen)."""

    def __init__(self, monkeypatch, hud=None):
        from arcadium.engine.canvas import Canvas

        self.said, text = [], Canvas.text

        def noted(c, txt, x, y, size=24.0, color=(238, 238, 242), weight="regular", align="left", anchor="baseline", **kw):
            out = text(c, txt, x, y, size, color, weight, align, anchor=anchor, **kw)
            wide = c.measure(txt, size, weight) * c.scale
            left, base = c.offset[0] + x * c.scale, c.offset[1] + y * c.scale
            left -= {"center": wide / 2, "right": wide}.get(align, 0.0)
            high = size * c.scale
            base += high * 0.35 if anchor == "middle" else 0.0
            self.said.append((txt, left, base - 0.74 * high, left + wide, base + 0.06 * high, color[3] if len(color) > 3 else 255))
            return out

        monkeypatch.setattr(Canvas, "text", noted)

    def frame(self, g, size):
        """One frame's words in a window of this shape, in UI pixels."""
        from arcadium.engine.canvas import Canvas

        self.said.clear()
        ctx = g.view.kit.ctx
        px = round(size[0] / 2), round(size[1] / 2)
        c, fbo = Canvas(ctx), ctx.simple_framebuffer(px, 4)

        class Gfx:
            ui_size = size

            def begin_ui(self, family=""):
                c.begin(fbo, px, scale=0.5)
                c.family = family
                return c

        was = g.view.ui_size
        g.view.ui_size, g.view.cam = size, art3d.camera(size[0] / size[1])
        g.view.hud.draw(Gfx(), 1e-6)
        out = [(txt, x0 * 2, y0 * 2, x1 * 2, y1 * 2, a) for txt, x0, y0, x1, y1, a in self.said if a > 20]
        boxes = g.view.hud.buttons(), g.view.hud.notices(), g.view.hud.panel()
        edge = [g.view.screen(*c)[1] for c in ((COLS / 2, -0.5), (COLS / 2, ROWS - 0.5))]
        g.view.ui_size = was
        c.release()
        fbo.release()
        return out, edge, boxes


def _apart(said):
    for a, b in itertools.combinations(said, 2):
        assert a[3] <= b[1] + 1 or b[3] <= a[1] + 1 or a[4] <= b[2] + 1 or b[4] <= a[2] + 1, (a, b)


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]:.0f}")
@pytest.mark.parametrize("device", ["keyboard", "touch"])
def test_no_word_covers_the_floor_or_another_word(engine, monkeypatch, size, device):
    """With the longest of everything: points, streak, speed, a warning with its lesson, and a lesson by itself."""
    written = Written(monkeypatch)
    engine.storage.game("serpent")["best:Maze"] = 88888
    g = _open(engine, "Maze", [(15 - i, 9) for i in range(9)], [(R.APPLE, (20, 12))])
    g.body = [(15, 9)] * 128
    g.score, g.streak, g.streak_t, g.speed_level, g.eaten = 98765, 5, 3.0, R.TOP, 99
    g.view.hud.start, g.view.hud.shown = 0.0, 98765
    g.input.last_device = device
    for what in ("pots", "ring", "gold", "slow", None):
        g.lesson = [what, 2.0, None] if what else None
        g.incoming, g.incoming_t, g.slow_t = (frozenset({(3, 3)}) if what == "pots" else None), 1.0, 0.0 if what else 3.0
        said, (top, _low), (buttons, strips, _panel) = written.frame(g, size)
        words = [s[0] for s in said]
        assert "98,765" in words and "x5" in words and "128" in words and "Top speed" in words and len(words) >= 7, words
        assert max(s[4] for s in said) < top - 8 and min(s[1] for s in said) > 12 and max(s[3] for s in said) < size[0] - 12, said
        _apart(said)
        for x, y, w, h in buttons.values():
            assert all(s[3] < x or s[1] > x + w or s[4] < y or s[2] > y + h for s in said), "nothing lies on a button"
            assert y + h < top
        for x0, x1, down in strips if not (len(strips) == 1 and strips[0][2] < 100) else ():
            assert all(s[3] < x0 or s[1] > x1 or s[4] < down or s[2] > down + 86 for s in said), "and trophies cover nothing"


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]:.0f}")
@pytest.mark.parametrize("mode", MODES)
def test_before_the_first_step(engine, monkeypatch, mode, size):
    written = Written(monkeypatch)
    engine.storage.game("serpent")[f"best:{mode}"] = 12345
    for device, words in (("keyboard", "Press an arrow key"), ("mouse", "Click beside its head"), ("touch", "Swipe"), ("gamepad", "Push the stick")):
        g = _open(engine, mode, started=False, device=device)
        said, _edge, _boxes = written.frame(g, size)
        told = [s[0] for s in said]
        assert mode in told and "Your best is 12,345" in told and any(t.startswith(words) for t in told) and any(t.startswith(hud3d.RULES[mode]) for t in told)
        assert min(s[1] for s in said) > 12 and max(s[3] for s in said) < size[0] - 12 and max(s[4] for s in said) < size[1] - 8
        assert not {"Length", "Speed"} & set(told), "there is nothing to count yet"
        _apart(said)


def _ended(engine, mode="Classic", bites=40, best=None, calm=False, device="keyboard"):
    """A run that is over, with everything to tell."""
    if best is not None:
        engine.storage.game("serpent")[f"best:{mode}"] = best
    g = _open(engine, mode, [(COLS - 1 - i, 9) for i in range(12)], [(R.APPLE, (4, 4))], calm=calm, device=device)
    dice = random.Random(2)
    kinds = [dice.choice(fruit3d.FRUIT) for _ in range(bites)]
    g.view.hud.meals = [(k, 380 if k == "gold" else 25 if k == "slow" else 50, 0 if k == "slow" else dice.randint(1, 5)) for k in kinds]
    g.score, g.eaten, g.best_streak, g.run_time, g.wasted = 23456, bites, 5, 734.0, 12
    engine.step(20, 1 / 60)
    assert g.dying
    return g


@pytest.mark.parametrize("size", SIZES, ids=lambda s: f"{s[0]:.0f}")
@pytest.mark.parametrize("device", ["keyboard", "touch"])
def test_the_end_is_told_in_full(engine, monkeypatch, size, device):
    written = Written(monkeypatch)
    for bites, best, calm in ((0, None, False), (9, 12000, True), (300, 99999, False)):
        g = _ended(engine, "Classic", bites, best, calm, device)
        hud = g.view.hud
        engine.step(150, 1 / 60)
        assert hud.opened > 0.5 and engine.top is g
        g.input.last_device = device
        said, _edge, (buttons, strips, (x, y, w, h)) = written.frame(g, size)
        told = [s[0] for s in said]
        assert {"23,456", "How it ended", "12:14", "12"} <= set(told) and hud.title in told, told
        assert " ".join(t for t in told if len(t) > 5 and t in hud.tip) == hud.tip, "nothing of the advice is cut off"
        assert any("below your best" in t or "more than before" in t or "first run" in t for t in told)
        assert x >= 12 and y > 20 + 86, "trophies have room above it"
        assert strips[0][2] + 86 < y
        for s in said:
            inside = x + 8 < s[1] and s[3] < x + w - 8 and y < s[2] and s[4] < y + h - 6
            assert inside or s[2] > y + h, s
        _apart(said)
        assert bool(buttons) == (device == "touch")


def test_bars_of_a_long_run_fit():
    for n in (0, 1, 5, hud3d.BARS, hud3d.BARS + 1, 500):
        rows = hud3d.bars([("plum", 10, 1 + i % 5) for i in range(n)])
        assert len(rows) <= hud3d.BARS and (n > hud3d.BARS or len(rows) == n) and all(1 <= r[1] <= 5 for r in rows)
    rows = hud3d.bars([("plum", 10, 1), ("gold", 380, 5), ("slow", 25, 0)])
    assert rows == [("plum", 1.0, 0), ("gold", 5.0, 380), ("slow", 0.0, 0)]
    long = hud3d.bars([("plum", 50, 5)] * 202 + [("gold", 400, 5), ("slow", 25, 0)])
    assert long[-1][0] == "gold" and long[-1][2] == 400 and long[-1][1] == 5.0, "a snail doesn't make a streak look broken"


# ---------------------------------------------------------------- how it goes on
def test_the_end_waits_for_whoever_was_still_steering(engine):
    g = _ended(engine)
    _key(pygame.K_SPACE)
    engine.step(2, 1 / 60)
    _key(pygame.K_SPACE, False)
    engine.step(2, 1 / 60)
    assert engine.top is g and engine.current_game is g, "not yet"
    engine.step(int(R.PATIENCE * 60) + 2, 1 / 60)
    _key(pygame.K_UP)
    engine.step(2, 1 / 60)
    _key(pygame.K_UP, False)
    assert engine.current_game is g, "an arrow key is no answer"
    _key(pygame.K_SPACE)
    engine.step(2, 1 / 60)
    _key(pygame.K_SPACE, False)
    engine.step(20, 1 / 30)
    assert engine.current_game is not g and not engine.current_game.dying and engine.top is engine.current_game


@pytest.mark.parametrize("key", [pygame.K_RETURN, pygame.K_ESCAPE])
def test_the_results_open_when_asked_for(engine, key):
    g = _ended(engine, bites=12)
    engine.step(int(R.PATIENCE * 60) + 4, 1 / 60)
    _key(key)
    engine.step(3, 1 / 60)
    _key(key, False)
    assert engine.top is not g and engine.current_game is g
    engine.pop()
    engine.back_to_hub()


def test_the_buttons_at_the_end(engine):
    for name, again in (("results", False), ("again", True)):
        g = _ended(engine, device="touch")
        engine.step(120, 1 / 60)
        g.input.last_device = "touch"
        x, y, w, h = g.view.hud.buttons()[name]
        W, H = g.view.ui_size
        _touch(engine, ((x + w / 2) / W, (y + h / 2) / H))
        engine.step(20, 1 / 30)
        assert (engine.current_game is not g) is again and (engine.top is engine.current_game) is again
        if not again:
            engine.pop()


def test_a_button_that_isn_t_there_yet_can_t_be_hit(engine):
    """Somebody who steers with the mouse may still be clicking."""
    g = _ended(engine, device="mouse")
    engine.step(int(R.PATIENCE * 60) - 18, 1 / 60)
    while g.view.hud.opened <= 0.45:
        g.input.last_device = "mouse"
        assert g.view.hud.buttons() == {} and g.view.hud.at((960.0, 1020.0)) is None
        engine.step(1, 1 / 60)
    engine.step(12, 1 / 60)
    g.input.last_device = "mouse"
    assert set(g.view.hud.buttons()) == {"again", "results"}


def test_a_finger_on_the_pause_button_pauses_and_steers_nowhere(engine):
    g = _open(engine, "Classic", [(12 - i, 9) for i in range(5)], device="touch")
    (x, y, w, h), (W, H) = g.view.hud.buttons()["pause"], g.view.ui_size
    _touch(engine, ((x + w / 2) / W, (y + h / 2) / H))
    assert engine.top is not g and engine.current_game is g and not g.queue and g.dir == (1, 0) and not g.fingers
    engine.pop()
    g.input.last_device = "keyboard"
    assert not g.view.hud.buttons(), "whoever has a key for it needs no button"


def test_the_classic_window_goes_straight_to_the_results(app):
    g = _run(app, body=[(COLS - 1 - i, 9) for i in range(4)])
    for _ in range(200):
        app.step(1, 1 / 60)
        if app.top is not g:
            break
    assert app.top is not g and g.death_t < 2.5
    app.back_to_hub()


def test_a_new_best_is_heard_once(engine):
    for best, times, later in ((100, 1, 1), (10 ** 9, 0, 0), (None, 0, 1)):     # (somebody's first run is the best one, but that is no news until the results)
        g = _ended(engine, best=best)
        said = []
        engine.audio.play = lambda name, *_a, said=said, **_k: said.append(engine.audio.instead.get(name, name))
        try:
            engine.step(200, 1 / 60)
            assert said.count("sp_best") == times == 1 - said.count("sp_lost") and g.view.hud.opened > 0
            _key(pygame.K_RETURN)
            engine.step(3, 1 / 60)
            _key(pygame.K_RETURN, False)
            assert engine.top is not g
            engine.step(150, 1 / 60)
            assert said.count("sp_best") == later, said
        finally:
            del engine.audio.play
        engine.pop()
        engine.back_to_hub()
        engine.storage.game("serpent").pop("best:Classic", None)
    assert engine.audio.instead == {}


def test_one_hears_it_come(engine):
    said = []
    engine.audio.play = lambda name, *_a, said=said, **k: said.append((name, k.get("pan", 0.0)))
    try:
        for hurry, calm in ((False, False), (True, False), (False, True)):
            engine.settings["reduced_motion"] = calm
            engine.back_to_hub()
            engine.launch(INFO, "Classic")
            g = engine.current_game
            g.view.shoot = lambda *_a: None
            g.place.update = lambda *_a: None
            said.clear()
            if hurry:
                engine.step(2, 1 / 60)
                g._begin((0, 1))
            engine.step(40, 1 / 60)
            turns = [s for s in said if s[0] == "sp_turn_palm"]
            assert len(turns) == (0 if calm else 1) and (calm or (turns[0][1] < 0) is not hurry), (hurry, calm, said)
    finally:
        del engine.audio.play


# ---------------------------------------------------------------- what it is drawn with
def test_every_fruit_has_its_small_picture():
    im = hud3d.small_pictures()
    assert im.get_size() == (128 * len(fruit3d.FRUIT), 128) and set(fruit3d.FRUIT) == set(fruit3d.MAKE) == set(fruit3d.LIGHT)
    a = pygame.surfarray.array_alpha(im)
    for i, kind in enumerate(fruit3d.FRUIT):
        part = a[i * 128:(i + 1) * 128]
        assert 0.12 < (part > 200).mean() < 0.75 and not part[0].any() and not part[-1].any() and not part[:, 0].any() and not part[:, -1].any(), kind


def test_the_ring_round_the_next_fruit_is_the_streak(engine, monkeypatch):
    from arcadium.engine.canvas import Canvas

    g = _open(engine, "Classic", [(12 - i, 9) for i in range(5)], [(R.APPLE, (20, 9)), (R.GOLD, (5, 5))])
    arcs = []
    monkeypatch.setattr(Canvas, "arc", lambda c, cx, cy, r, thick, start, end, color, intensity=1.0: arcs.append((cx, (end - start) / math.tau)))
    engine.step(1, 1 / 240)
    assert len(arcs) == 1, "without a streak only the golden one is in a hurry"
    arcs.clear()
    g.streak, g.streak_t = 2, 3.0
    engine.step(1, 1 / 240)
    (_x, left), = [one for one in arcs if abs(one[0] - g.view.screen(20, 9, 0.09)[0]) < 1]
    assert len(arcs) == 2 and abs(left - g.streak_t / R.STREAK_WINDOW) < 0.01


def test_the_launcher_has_its_picture():
    light = lights.light_of("serpent")
    assert "serpent" in lights.LIGHTS and light.kind == "sun" and 0.5 < light.at < 0.8
    key, fill, glow = lights.read("serpent")
    assert key.get_size() == fill.get_size() == (2560, 1440) and glow.get_size() == lights.GLOW
    assert pygame.image.load(str(lights.FOLDER / "serpent-tile.jpg")).get_size() == (360, 360)
    with_it, without = (lights.shown(lights.unpack(pygame.surfarray.array3d(pygame.transform.smoothscale(key, (320, 180)))) * k, lights.unpack(pygame.surfarray.array3d(pygame.transform.smoothscale(fill, (320, 180)))), light).mean()
                        for k in (1.0, 0.0))
    assert with_it > without * 1.15, "one sees it when the sun comes in"


def test_the_shapes_of_its_picture_are_the_game_s(tmp_path, monkeypatch):
    import importlib.util

    spec = importlib.util.spec_from_file_location("serpent_shapes", Path(__file__).resolve().parents[1] / "tools" / "serpent_shapes.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    made = tool.serpent()
    assert {"scales", "face", "gum", "iris", "fork"} == set(made)
    p = np.asarray(made["scales"].positions)
    assert p[:, 2].min() < -art3d.DEEP - art3d.KERB and p[:, 1].min() > -0.08 and serpent3d.BEHIND > 0, "it comes from beyond the edge"
