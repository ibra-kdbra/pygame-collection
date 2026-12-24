"""Marble Garden's interface: what it says is true and said in time, the clock never shows seconds that are not there yet,
hints come when they help and then stop, a clear counts from the moment the marble is home, and nothing lies on top of
anything else in any window."""

import math

import numpy as np
import pygame
import pytest

from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.marble_tilt import game as mg
from arcadium.games.marble_tilt import hud3d, menu3d, physics
from arcadium.games.marble_tilt.levels import COURSES
from arcadium.games.marble_tilt.physics import centre

from . import test_marble_garden_3d as kit3d
from .test_marble_garden_3d import _open, _pressed, _until
from .test_marble_garden_feel import _Ears, _play

engine = kit3d.engine                                   # the same thinly planted window
WINDOWS = ((960, 1080), (1080, 1080), (1280, 1080), (1440, 1080), (1728, 1080), (1920, 1080), (2580, 1080), (3840, 1080))


def _put(g, x, z):
    """The marble lies here, in either window."""
    mb = g.marble
    mb.x, mb.z, mb.vx, mb.vz = x, z, 0.0, 0.0
    if g.view is not None:
        g.view.at = (x, z)


# ---------------------------------------------------------------- numbers and words
def test_times_and_goals_are_written_as_the_clock_shows_them():
    assert [mg.seconds(t) for t in (9.04, 38.4, 60.0, 65.2)] == ["9.0 s", "38.4 s", "1:00.0", "1:05.2"]
    for c in COURSES:
        need = mg.star_time(c.time_limit)
        assert mg.stars_for(need, c.time_limit, 0, 1) == 2 and need - c.time_limit * mg.STAR2_LEFT < 0.1, c.name
        home, left, gems = mg.goals(c)
        assert home == "Reach the cup" and left == f"{need:g} s left" and str(len(c.gems)) in gems


@pytest.mark.parametrize("i", range(len(COURSES)))
def test_the_way_home_grows_as_you_get_there(i):
    c = COURSES[i]
    way = physics.way_left(c)
    assert physics.way_home(c, *centre(c.start)) == 0.0 and physics.way_home(c, *centre(c.exit)) == 1.0
    cell, seen = c.start, []
    while cell != c.exit:
        seen.append(physics.way_home(c, *centre(cell)))
        cell = min((q for q in ((cell[0] + dx, cell[1] + dz) for dx, dz in kit3d.WAYS) if q in way), key=lambda q: way[q])
    assert seen == sorted(seen) and len(set(seen)) == len(seen)
    assert all(g in way for g in c.gems), "every gem has its place on the way"
    for hole in c.holes:
        assert 0.0 <= physics.way_home(c, *centre(hole)) <= 1.0


ENDINGS = [                                             # seconds over the star's mark, gems missing, falls, best so far (None, or against this run)
    ((5.0, 0, 0, None), "Flawless", "Nothing left to win here but a faster time."),
    ((5.0, 0, 0, 2.0), "Flawless", "2.0 s faster than ever before."),
    ((5.0, 0, 0, -3.0), "Flawless", "3.0 s behind your best."),
    ((5.0, 0, 1, 0.0), "Every star", "Exactly as fast as your best."),
    ((5.0, 1, 0, None), "Nice roll", "1 more gem for the third star."),
    ((5.0, 3, 0, None), "Nice roll", "3 more gems for the third star."),
    ((-2.5, 1, 0, None), "Home at last", "2.5 s faster keeps the second star."),
    ((-3.0, 1, 1, None), "Home at last", "Without the fall, that was two stars."),
    ((-7.0, 0, 2, None), "Home at last", "Without the falls, that was three stars."),
]


@pytest.mark.parametrize(("how", "title", "tip"), ENDINGS)
def test_a_clear_says_what_it_was_and_what_would_make_it_better(app, how, title, tip):
    over, missing, falls, best = how
    g = _play(app, 6)
    g.time_left, g.falls = g.limit * mg.STAR2_LEFT + over, falls
    for cell in list(g.marble.gems)[missing:]:
        g.marble.gems.discard(cell)
    g.marble.collected = g.total_gems - missing
    if best is not None:
        g._prog()["6"] = {"stars": 1, "time": g.limit - g.time_left + best, "score": 1}
    g._begin_win()
    assert g.ending() == (title, tip)
    said = g.done["stars"]
    assert said == (1 if over < 0 else 3 if not missing else 2)


def test_a_loss_says_why(app):
    g = _play(app, 6)
    ends = []

    def lose(cell, falls=0, state="play", gems=0):
        g.load_course(6)
        g.time_left, g.falls, g.marble.state = 0.0, falls, state
        for q in list(g.marble.gems)[:g.total_gems - gems]:
            g.marble.gems.discard(q)
            g.marble.collected += 1
        g.marble.x, g.marble.z = centre(cell)
        g._begin_lose()
        ends.append(g.ending())

    x, z = g.course.exit
    lose((x - 1, z))
    lose((3, 1), falls=3)
    lose((3, 1), state="falling")
    lose((3, 1), gems=4)
    lose((3, 1))
    assert ends[0] == ("So close", "The cup was just ahead.")
    assert ends[1] == ("Time's up", "3 falls took 12 seconds. Lean less near the edges.")
    assert ends[2] == ("Time's up", "That fall took the last 4 seconds.")
    assert ends[3] == ("Time's up", "The 4 gems left behind were worth 6 seconds.")
    assert ends[4][1].startswith("You were ") and ends[4][1].endswith("% of the way to the cup.")


# ---------------------------------------------------------------- the rules round it
def test_a_clear_counts_from_the_moment_the_marble_is_home(app):
    g = _play(app, 2)
    g.phase = "run"
    g.time_left = 30.0
    _put(g, *centre(g.course.exit))
    g.update(1 / 60)
    assert g.phase == "win" and g._stars(2) == 2 and g._best_time(2) == pytest.approx(g.limit - 30.0, abs=0.1), "saved before a word is said"
    g.load_course(2)
    g.phase = "run"
    g.time_left = 10.0
    _put(g, *centre(g.course.exit))
    g.update(1 / 60)
    assert g.done["stars"] == 1 and g._stars(2) == 2 and g._best_time(2) == pytest.approx(g.limit - 30.0, abs=0.1), "a worse run takes nothing away"


def test_the_classic_window_keeps_its_pace_and_says_the_same(app):
    g = _play(app, 2)
    g.phase = "run"
    _put(g, *centre(g.course.exit))
    said = {}
    g.game_over = lambda score, **kw: said.update(kw, score=score, at=g.win_t)
    for _ in range(90):
        g.update(1 / 60)
        if said:
            break
    assert mg.WIN_FOR < said["at"] < mg.WIN_FOR + 0.05 and (said["title"], said["subtitle"]) == g.ending() and g.result_label == "Stars in all"
    assert said["next_label"] == "Next course" and said["stats"][0] == ("Pond Hop", "2 stars")


def test_the_last_course_leads_back_to_the_others(app):
    g = _play(app, 11)
    g.phase = "run"
    _put(g, *centre(g.course.exit))
    said = {}
    g.game_over = lambda score, **kw: said.update(kw)
    for _ in range(90):
        g.update(1 / 60)
    assert said["next_label"] == "Courses" and said["title"].endswith("all courses clear")
    said["next_action"]()
    assert g.screen == "select" and g.sel == 11


def test_the_second_star_is_missed_and_can_come_back(app, monkeypatch):
    g = _play(app, 1)
    ears = _Ears(g, monkeypatch)
    g._read_input = lambda: (0.0, 0.0)
    g.phase, mark = "run", g.limit * mg.STAR2_LEFT
    g.time_left = mark + 0.01
    g.update(1 / 60)
    assert not g.in_time and len(ears.named("mt_dim")) == 1 and not ears.named("mt_star")
    _put(g, *centre(g.course.gems[0]))
    g.update(1 / 60)
    g.update(1 / 60)
    assert g.in_time and len(ears.named("mt_star")) == 1, "the gem's seconds were enough"
    g.time_left = mark + 0.01
    g.update(1 / 60)
    assert len(ears.named("mt_dim")) == 2
    t = _play(app, 1, mode="Time Attack")
    quiet = _Ears(t, monkeypatch)
    t._read_input = lambda: (0.0, 0.0)
    t.phase, t.time_left = "run", t.limit * mg.STAR2_LEFT + 0.01
    t.update(1 / 60)
    assert not t.in_time and not quiet.named("mt_dim"), "there are no stars to lose in a Time Attack"


# ---------------------------------------------------------------- nothing on top of anything else
@pytest.mark.parametrize("size", WINDOWS)
def test_the_course_select_fits_every_window(size):
    W, H = size
    cards = [menu3d.as_rect(menu3d.card_rect(i, size)) for i in range(12)]
    panel, play = menu3d.as_rect(menu3d.panel_rect(size)), menu3d.as_rect(menu3d.play_rect(size))
    for i, a in enumerate(cards):
        assert a.left >= 0 and a.right <= W and a.bottom < H - 90 and a.w > 120, "and above the foot"
        assert not any(a.colliderect(b) for b in cards[i + 1:]) and not a.colliderect(panel)
    assert panel.contains(play) and panel.right <= W and panel.bottom < H - 40
    x, y = menu3d.back_at(size)
    assert y + menu3d.BACK < cards[0].top and x - menu3d.BACK >= 0


@pytest.mark.parametrize("size", WINDOWS)
@pytest.mark.parametrize("course", [0, 6, 11])
def test_the_instruments_leave_each_other_room(engine, size, course):
    g = _open(engine, course)
    v, hud = g.view, g.view.hud
    was = v.ui_size
    try:
        v.ui_size = size
        x, w, _gems = hud._slots()
        assert x > size[0] / 2 + hud3d.DIAL and x + w <= size[0], "the gems beside the stopwatch"
        assert hud._slot(0)[0] > x and hud._slot(g.total_gems - 1)[0] < x + w
        restart, levels = hud.button_rect("restart"), hud.button_rect("levels")
        assert not restart.colliderect(levels) and restart.right <= size[0] and hud._edges()[0] + 2 * hud3d.LEVEL < levels.left
        hud.touch_a = 1.0
        px, py, r = hud.pause_at()
        x, w, _gems = hud._slots()
        assert x > size[0] / 2 + hud3d.DIAL and (x + w < px - r or py - r > 30 + 96), "and with a pause button too"
    finally:
        v.ui_size, hud.touch_a = was, 0.0


# ---------------------------------------------------------------- a course, as it is told (GPU)
class _Said:
    """Every word the HUD writes, with where it wrote it."""

    def __init__(self, monkeypatch):
        self.words = {}
        real = Canvas.text

        def text(c, words, x, y, *a, **k):
            colour = a[1] if len(a) > 1 else k.get("color", (0, 0, 0))
            if len(colour) < 4 or colour[3] > 8:
                self.words[words] = (x, y)
            return real(c, words, x, y, *a, **k)

        monkeypatch.setattr(Canvas, "text", text)

    def now(self, app, dt=1 / 60):
        self.words.clear()
        app.step(1, dt)
        return self.words


def _ready(app, course, **kw):
    g = _open(app, course, **kw)
    g._far_t = 1e9
    _until(app, lambda: g.phase == "ready" and g.drop_y == 0 and g.view.risen > 1.5)
    app.step(20, 1 / 30)
    return g


def _end(app, g, left=None, falls=0):
    """The marble is put in the cup."""
    g.phase = "run"
    g.falls = falls
    if left is not None:
        g.time_left = left
    _put(g, *centre(g.course.exit))
    app.step(1, 1 / 60)
    assert g.phase == "win"


def test_a_courses_name_goes_to_its_plate(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, 4)
    _until(engine, lambda: g.view.risen > 0.6)
    middle = said.now(engine)["Slope Garden"]
    assert abs(middle[0] - g.view.ui_size[0] / 2) < 420 and middle[1] > 400 and "Not cleared yet" not in said.words, "the plate waits for it"
    _until(engine, lambda: g.view.risen > 1.5)
    corner = said.now(engine)["Slope Garden"]
    assert corner[0] < 120 and corner[1] < 120 and "Not cleared yet" in said.words


def test_what_is_new_is_pointed_at_until_the_course_is_cleared(engine, monkeypatch):
    said = _Said(monkeypatch)
    for course, calls in hud3d.CALLS.items():
        g = _ready(engine, course)
        words = said.now(engine)
        for what, line in calls:
            assert line in words, (COURSES[course].name, line)
            x, z, y = g.view.hud._thing(what)
            at, (lx, ly) = g.view.screen(x, z, y), words[line]
            assert 40 < math.dist(at, (lx, ly)) < 420, "beside what it is about"
            assert -40 < lx < g.view.ui_size[0] and 0 < ly < 1080 - 60, line
        g.phase = "run"
        engine.step(30, 1 / 30)
        assert not any(line in said.now(engine) for _w, line in calls), "gone once you play"
    g = _ready(engine, 0, cleared=3)
    assert not any(line in said.now(engine) for _w, line in hud3d.CALLS[0]) and "Reach the cup" in said.words
    g = _ready(engine, 0, mode="Time Attack")
    assert "Fastest total wins" in said.now(engine) and "Reach the cup" not in said.words


def test_the_clock_never_shows_seconds_that_are_still_on_their_way(engine, monkeypatch):
    g = _ready(engine, 6)
    hud = g.view.hud
    g.phase = "run"
    left = g.time_left = 40.0
    _put(g, *centre(g.course.gems[1]))
    engine.step(1, 1 / 60)
    assert g.time_left == pytest.approx(left + physics.GEM_BONUS, abs=0.03) and hud.clock == pytest.approx(left, abs=0.03)
    assert g.marble.collected == 1 and hud.lit == 0
    seen = []
    for _ in range(50):
        engine.step(1, 1 / 60)
        seen.append((hud.clock, hud.lit, len(hud.notes)))
    assert hud.clock == g.time_left and hud.lit == 1 and not hud.notes
    steps = np.diff([s[0] for s in seen])
    assert (steps > 0).sum() == 1, "they are added in one go"
    g.time_left = 4.0
    _put(g, *centre(g.course.gems[2]))
    engine.step(1, 1 / 60)
    assert hud.clock == g.time_left and hud.lit == 2, "at the last moment the clock is told at once"


def test_with_reduced_motion_everything_is_simply_there(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, 4)
    engine.settings["reduced_motion"] = True
    try:
        assert g.view.calm
        g.load_course(4)
        words = said.now(engine)
        assert words["Slope Garden"][0] < 120 and "Not cleared yet" in words
        g.phase = "run"
        _put(g, *centre(g.course.gems[0]))
        engine.step(1, 1 / 60)
        assert g.view.hud.clock == g.time_left and g.view.hud.lit == 1
        at = said.now(engine)["+1.5 s"]
        assert said.now(engine, 1 / 10)["+1.5 s"] == at, "it does not fly"
        g._to_select()
        assert g.view.menu._in(9.0) == 1.0, "new stars are there from the start"
    finally:
        engine.settings["reduced_motion"] = False


def test_a_hint_comes_when_it_helps_and_twice_at_most(engine, monkeypatch):
    g = _ready(engine, 1)
    hud, shown = g.view.hud, []
    g.data.pop("tips", None)

    def close_to_the_mark():
        g.load_course(1)
        hud.tips_done.clear()
        g.phase = "run"
        engine.step(1, 1 / 60)
        hud.tip_wait = 0.0
        g.time_left = g.limit * (mg.STAR2_LEFT + 0.05)
        engine.step(1, 1 / 60)
        shown.append(hud.tip[0] if hud.tip else None)

    for _ in range(4):
        close_to_the_mark()
    assert shown == ["mark", "mark", None, None] and g.data["tips"]["mark"] == 2
    g.data["tips"] = {}
    hud.tips_done.clear()
    g.falls = 2
    hud.tip_wait = 0.0
    g.time_left = g.limit * 0.9
    engine.step(1, 1 / 60)
    assert hud.tip[0] == "soft"
    g._begin_lose()
    engine.step(30, 1 / 60)
    assert hud.tip is None, "it makes way for the end"


def test_the_stars_are_awarded_one_by_one(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _ready(engine, 0)
    ears = _Ears(g, monkeypatch)
    for cell in list(g.marble.gems):
        g.marble.gems.discard(cell)
        g.marble.collected += 1
    _end(engine, g, left=20.0)
    bells = []
    while g.win_t < 2.6:
        engine.step(1, 1 / 60)
        bells.append(len(ears.named("mt_star")))
    assert bells[-1] == 3 and [bells.index(n) / 60 for n in (1, 2, 3)] == pytest.approx(mg.STARS_AT, abs=0.05)
    pitches = [p[2] for p in ears.named("mt_star")]
    assert pitches == sorted(pitches) and len(set(pitches)) == 3, "each a step higher"
    words = said.now(engine)
    assert {"Flawless", "Home", "20.0 s left", "Every gem", "New best", "10.0 s"} <= set(words)
    assert not g.over
    _until(engine, lambda: g.over, step=1 / 30)
    assert mg.WIN_PANEL <= g.win_t < mg.WIN_PANEL + 0.1


@pytest.mark.parametrize("won", [True, False])
def test_a_press_goes_on_but_not_by_accident(engine, won):
    g = _ready(engine, 0)
    if won:
        _end(engine, g)
    else:
        g.phase, g.time_left = "run", 0.001
        engine.step(1, 1 / 60)
        assert g.phase == "lose"

    def tap(key=pygame.K_SPACE):
        pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
        engine.step(1, 1 / 60)
        pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))
        engine.step(1, 1 / 60)

    tap()
    assert not g.over, "a hand still on the keys skips nothing"
    _until(engine, lambda: g.phase_t > mg.SKIP_AFTER + 0.05, step=1 / 60)
    tap()
    assert g.over
    g.load_course(0)
    _until(engine, lambda: g.phase == "ready")
    _end(engine, g)
    _until(engine, lambda: g.phase_t > 0.5, step=1 / 60)
    tap(pygame.K_r)
    assert engine.top is g and not g.over and g.idx == 0 and g.phase in ("intro", "ready") and g.done is None, "R is straight back at it"
    assert g._stars(0) >= 1, "and the clear still counted"


def test_new_stars_and_courses_arrive_once(engine, monkeypatch):
    g = _open(engine, cleared=3)
    menu = g.view.menu
    g.data.pop("seen", None)
    g._enter_select()
    assert not menu.fresh and not menu.opening, "what was won before there was anything to see is not news"
    g.load_course(3)
    g.done = None
    g.time_left, g.falls = g.limit * 0.6, 0
    ears = _Ears(g, monkeypatch)
    g._begin_win()
    g._to_select()
    assert g.sel == 3 and list(menu.fresh) == [(3, 0), (3, 1)] and list(menu.opening) == [4]
    arrive = [*menu.fresh.values(), menu.opening[4]]
    assert arrive == sorted(arrive) and menu._in(arrive[0]) == 0.0
    engine.step(120, 1 / 60)
    assert len(ears.named("mt_star")) >= 2 and all(menu._in(t) == 1.0 for t in arrive)
    g._enter_select()
    assert not menu.fresh and not menu.opening, "seen is seen"


def test_ways_out_of_the_course_select(engine):
    for how in ("escape", "back", "button"):
        g = _open(engine)
        engine.step(3)
        if how == "button":
            _pressed(engine, g.view.menu.back_rect())
        else:
            key = pygame.K_ESCAPE if how == "escape" else pygame.K_BACKSPACE
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
            engine.step(1)
            pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))
        _until(engine, lambda: engine.current_game is None, most=60)


def _tap(app, at):
    """A finger at ``at`` (interface pixels)."""
    k = app.engine.window_size[1] / 1080
    pos = (round(at[0] * k), round(at[1] * k))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=True))
    app.step(1)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=True))
    app.step(1)


def test_a_finger_looks_first_and_plays_second(engine):
    g = _open(engine, cleared=5)
    engine.step(3)
    at = g.view.menu.press_rect(2).center
    _tap(engine, at)
    assert g.input.last_device == "touch" and g.screen == "select" and g.sel == 2
    _tap(engine, at)
    assert g.screen == "play" and g.idx == 2
    _until(engine, lambda: g.phase == "ready")
    engine.step(20, 1 / 30)
    top = engine.top
    x, y, _r = g.view.hud.pause_at()
    _tap(engine, (x, y))
    assert engine.top is not top and g.drag is None, "the pause button, not a tilt"


def test_the_gamepad_reaches_the_courses(engine):
    g = _ready(engine, 1, cleared=3)
    g.input.last_device = "gamepad"
    real = g.input.pressed
    g.input.pressed = lambda action: action == "action3" or real(action)
    try:
        engine.step(1)
    finally:
        g.input.__dict__.pop("pressed", None)
    assert g.screen == "select" and g.sel == 1
    assert ("L / Y", "Course select") in by_id("marble_tilt").controls


def test_a_time_attack_says_how_it_stands(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _ready(engine, 2, mode="Time Attack")
    g.ta_ms = 60000
    _end(engine, g, left=30.0)
    _until(engine, lambda: g.phase == "next")
    engine.step(3, 1 / 60)
    used = g.limit - 30.0
    words = said.now(engine)
    assert "Pond Hop clear" in words and mg.seconds(used) in words and mg.seconds(60.0 + used) in words
    _until(engine, lambda: g.idx == 3, step=1 / 30)
    g.phase, g.time_left = "run", 0.001
    engine.step(1, 1 / 60)
    _until(engine, lambda: g.phase_t > 0.9)
    assert any(w.startswith("COURSE 4 OF 12") for w in said.now(engine)) and any(w.startswith("0 of 4 gems") for w in said.words)


# ---------------------------------------------------------------- the launcher
def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.marble_tilt as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    info = by_id("marble_tilt")
    art = render_thumbnail(info, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(info, (320, 180), 1.0)             # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()
