"""Blockfall's interface: a piece that goes where a finger leads it and never by accident, words about a run that are true, hints that
come when they help and then stop, records that survive a save file full of nonsense, a press that goes on but not too early, and in no
window anything on top of anything else, or in front of the field while a piece is falling."""

import math
import random

import numpy as np
import pygame
import pytest

from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.blockfall import art3d, hud3d, panels3d, story
from arcadium.games.blockfall import game as bf
from arcadium.games.blockfall import hands as H
from arcadium.games.blockfall import logic as L

from . import test_blockfall_3d as kit3d
from .test_blockfall_3d import FOUR, LONG, MARATHON, ULTRA, _deal, _finger, _key, _open

hall = kit3d.engine                                     # the same window
tools = kit3d.tools
INFO = by_id("blockfall")
SIZE = kit3d.SIZE
STEP, MIDDLE = 40.0, 960.0
WINDOWS = ((608, 1080), (720, 1080), (810, 1080), (1080, 1080), (1263, 1080), (1279, 1080), (1280, 1080), (1440, 1080), (1920, 1080), (2580, 1080), (3840, 1080))
DEVICES = ("keyboard", "mouse", "touch", "gamepad")
KEPT = ("runs", "lines", "fast", "tips", "told")


def _forget(app):
    app.settings["reduced_motion"] = False
    app.toasts.items.clear()
    saved = app.storage.game("blockfall")
    for key in [k for k in saved if k.startswith("best")]:
        del saved[key]
    for what in KEPT:
        app.storage.game_data("blockfall").pop(what, None)


@pytest.fixture
def engine(hall):
    """Every test meets somebody who has never played this."""
    _forget(hall)
    yield hall
    hall.input.touches.clear()
    _forget(hall)


@pytest.fixture
def classic(app):
    app.storage.game("blockfall")["seen_help"] = True
    return app


def _know(app, mode, best=None, fast=0, **what):
    """The save file of somebody who has played here before: runs, the most lines, the best score and the shortest day."""
    if best is not None:
        app.storage.game("blockfall")[f"best:{mode}"] = best
    data = app.storage.game_data("blockfall")
    if fast:
        data["fast"] = {"seconds": fast}
    for k, v in what.items():
        data.setdefault(k, {})[mode] = v


def _play(app, mode=MARATHON, piece=("T", 0, 3, 4)):
    """A run in the classic window, with a piece in hand."""
    app.launch(INFO, mode)
    g = app.current_game
    _deal(g)
    g.started, g.piece = True, L.Piece(*piece)
    g._refresh_ghost()
    return g


# ---------------------------------------------------------------- a finger, and what it wants
def _lead(path, dt=1 / 60, who=1, hands=None, middle=MIDDLE, release=True):
    """A press that goes along ``path`` (a list of places, one for every step), and everything it said on its way."""
    hands = hands or H.Hands()
    said = [hands.update(dt, {who: path[0]}, {who: path[0]}, STEP, middle)]
    for at in path[1:]:
        said.append(hands.update(dt, {who: at}, {}, STEP, middle))
    if release:
        said.append(hands.update(dt, {}, {}, STEP, middle))
    return said


def _sum(said):
    return (sum(m.steps for m in said), sum(m.rows for m in said), [w for m in said for w in m.turns], sum(m.drop for m in said), sum(m.hold for m in said))


def _line(x0, y0, x1, y1, seconds, dt=1 / 60):
    n = max(1, round(seconds / dt))
    return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]


def test_a_piece_goes_as_far_as_the_finger_does():
    for columns in range(-9, 10):
        for more in (-0.3, 0.0, 0.3):
            if columns:
                steps, rows, turns, drop, hold = _sum(_lead(_line(900, 500, 900 + (columns + more) * STEP, 500, 0.8)))
                assert (steps, rows, turns, drop, hold) == (columns, 0, [], 0, 0), (columns, more)
    there = _line(900, 500, 900 + 5 * STEP, 500, 0.5)
    assert _sum(_lead([*there, *reversed(there)]))[0] == 0, "and back again"
    # it is known early that it moves, and never jumps
    said = _lead(_line(900, 500, 900 + 4 * STEP, 500, 1.0))
    assert next(i for i, m in enumerate(said) if m.steps) / 60 == pytest.approx(0.6 / 4, abs=0.04) and max(m.steps for m in said) == 1


def test_a_finger_that_trembles_moves_nothing():
    rng = random.Random(2)
    path = [(900 + rng.uniform(-9, 9), 500 + rng.uniform(-9, 9)) for _ in range(120)]
    assert _sum(_lead(path)) == (0, 0, [], 0, 0)


@pytest.mark.parametrize("fps", [24, 30, 60, 144, 240])
def test_it_is_the_same_hand_at_every_frame_rate(fps):
    dt = 1 / fps
    assert _sum(_lead(_line(900, 500, 900 + 3 * STEP, 500, 0.5, dt), dt)) == (3, 0, [], 0, 0)
    assert _sum(_lead(_line(900, 300, 900, 300 + 6 * STEP, 1.5, dt), dt)) == (0, 6, [], 0, 0), "a slow pull drops nothing"
    steps, _rows, turns, drop, hold = _sum(_lead(_line(900, 300, 925, 620, 0.12, dt), dt))
    assert (steps, turns, drop, hold) == (0, [], 1, 0), "a flick, and not quite a straight one"
    assert _sum(_lead(_line(900, 700, 880, 420, 0.12, dt), dt)) == (0, 0, [], 0, 1)
    assert _sum(_lead([(900, 500)] * max(2, round(0.12 / dt)), dt)) == (0, 0, [-1], 0, 0)


def test_a_tap_turns_the_way_of_its_side_and_a_long_press_does_not():
    tap = [(1200.0, 500.0), (1203.0, 502.0)]
    assert _sum(_lead(tap))[2] == [1] and _sum(_lead([(700.0, 500.0)] * 3))[2] == [-1]
    assert _sum(_lead([(700.0, 500.0)] * 3, who="mouse"))[2] == [1], "a mouse has a wheel for that"
    assert _sum(_lead(tap[:1]))[2] == [1], "as short as a tap can be"
    assert _sum(_lead([(1200.0, 500.0)] * 40)) == (0, 0, [], 0, 0)
    assert _lead(tap)[-1].at == tap[-1] and _lead(_line(900, 500, 1000, 500, 0.5))[-1].at is None


def test_a_hand_that_goes_up_and_down_saves_nothing_up():
    """Down three rows, up again, and down as far as before: that is what one pulls, no more and no less."""
    down, up = _line(900, 300, 900, 300 + 3 * STEP, 0.6), _line(900, 300 + 3 * STEP, 900, 300, 0.6)
    assert _sum(_lead([*down, *up]))[:2] == (0, 3) and _sum(_lead([*down, *up, *down]))[1] in (6, 7)


def test_across_and_down_keep_out_of_each_others_way():
    """A pull that drifts, and a drag that sags: neither does what it isn't about."""
    assert _sum(_lead(_line(900, 300, 900 + 1.6 * STEP, 300 + 6 * STEP, 1.2)))[:2] == (0, 6)
    assert _sum(_lead(_line(900, 300, 900 + 6 * STEP, 300 + 1.6 * STEP, 1.2)))[:2] == (6, 0)
    bend = [*_line(900, 300, 900 + 3 * STEP, 300, 0.4), *_line(900 + 3 * STEP, 300, 900 + 3 * STEP, 300 + 4 * STEP, 0.8)]
    steps, rows, *_ = _sum(_lead(bend))
    assert steps == 3 and rows in (3, 4)


def test_a_pull_is_only_for_the_piece_it_was_begun_with():
    hands = H.Hands()
    said = _lead(_line(900, 300, 900, 300 + 5 * STEP, 0.6), hands=hands, release=False)
    assert _sum(said)[1] == 5
    hands.fresh()
    on = [hands.update(1 / 60, {1: (900.0, 500.0 + 7 * i)}, {}, STEP, MIDDLE) for i in range(1, 30)]
    assert not any(on), "the next one is not pulled along"
    assert not hands.update(1 / 60, {}, {}, STEP, MIDDLE).drop
    hands = H.Hands()
    _lead(_line(900, 300, 900, 300 + 5 * STEP, 0.6), hands=hands, release=False)
    hands.fresh()
    for _ in range(8):
        hands.update(1 / 60, {1: (900.0, 500.0)}, {}, STEP, MIDDLE)
    again = [hands.update(1 / 60, {1: at}, {}, STEP, MIDDLE) for at in _line(900, 500, 900, 500 + 3 * STEP, 0.5)]
    assert _sum(again)[1] == 3, "but once it has stopped, it can pull again"
    # across is another matter: whoever is on the way to the wall goes on
    hands = H.Hands()
    _lead(_line(500, 300, 500 + 3 * STEP, 300, 0.4), hands=hands, release=False)
    hands.fresh()
    assert _sum([hands.update(1 / 60, {1: at}, {}, STEP, MIDDLE) for at in _line(620, 300, 620 + 3 * STEP, 300, 0.4)])[0] == 3


def test_one_finger_leads_and_another_taps():
    hands, moves = H.Hands(), []
    path = _line(500, 600, 500 + 5 * STEP, 600, 1.0)
    for i, at in enumerate(path):
        down, new = {1: at}, {1: at} if i == 0 else {}
        if 20 <= i < 26:
            down[2] = (1500.0, 700.0)
        if i == 20:
            new = {2: down[2]}
        moves.append(hands.update(1 / 60, down, new, STEP, MIDDLE))
    assert _sum(moves)[:3] == (5, 0, [1])
    hands.clear()
    assert not hands.on and hands.lead is None


# ---------------------------------------------------------------- in the game itself
@pytest.mark.parametrize("which", ["engine", "classic"])
def test_a_mouse_can_do_it_all(request, which):
    a = request.getfixturevalue(which)
    if which == "engine":
        g, w, h = _open(a, piece=("T", 0, 3, 4), device="mouse"), *SIZE
        k = SIZE[0] / g.view.ui_size[0]
    else:
        g, w, h, k = _play(a), 1280, 720, 1.0
    column, _middle = g._reach()
    x, y = w * 0.36, h * 0.62                           # (somewhere in the hall, on no button)

    def move(px, py):
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(round(px), round(py)), rel=(0, 0), buttons=(1, 0, 0), touch=False))
        a.step(1)

    def press(button=1, down=True):
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN if down else pygame.MOUSEBUTTONUP, pos=(round(x), round(y)), button=button, touch=False))
        a.step(1)

    move(x, y)
    assert g.hover is None
    press()
    for i in range(1, 13):
        move(x + i * column * k * 2 / 12, y)
    assert g.piece.x == 5 and g.led
    press(down=False)
    assert g.piece.rot == 0, "that was no tap"
    move(x, y)
    press()
    press(down=False)
    assert g.piece.rot == 1
    pygame.event.post(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1, precise_x=0.0, precise_y=1.0, flipped=False))
    a.step(1)
    assert g.piece.rot == 0
    kind = g.piece.kind
    press(3)
    press(3, False)
    assert g.hold_kind == kind
    old, n = g.piece, g.pieces
    x, y = w * 0.36, h * 0.30
    move(x, y)
    press()
    for i in range(1, 5):
        move(x, y + i * column * k * 1.4)
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(round(x), round(y + 5 * column * k)), button=1, touch=False))
    a.step(1)
    assert g.piece is not old and g.pieces == n + 1 and any(g.grid[L.ROWS - 1]) and g.drops == 1


def test_fingers_lead_and_the_press_that_begins_does_nothing_else(engine):
    g = _open(engine, started=False, device="touch")
    g.piece = L.Piece("T", 0, 3, 4)
    at = (0.30, 0.55)
    _finger(pygame.FINGERDOWN, 1, *at)
    engine.step(1)
    _finger(pygame.FINGERUP, 1, *at)
    engine.step(2)
    assert g.started and g.piece.rot == 0 and not g.hands.on, "the touch that starts the run is no tap"
    _finger(pygame.FINGERDOWN, 2, *at)
    engine.step(1)
    column = g._reach()[0] / g.view.ui_size[0]
    for i in range(1, 9):
        _finger(pygame.FINGERMOTION, 2, at[0] - 3 * column * i / 8, at[1])
        engine.step(1)
    assert g.piece.x == 0
    _finger(pygame.FINGERDOWN, 3, 0.62, 0.6)            # and another one taps meanwhile
    engine.step(2)
    _finger(pygame.FINGERUP, 3, 0.62, 0.6)
    engine.step(1)
    assert g.piece.rot == 1 and g.view.hud.marks
    _finger(pygame.FINGERUP, 2, at[0] - 3 * column, at[1])
    engine.step(1)
    assert not g.hands.on
    _finger(pygame.FINGERDOWN, 4, 0.3, 0.6)             # so short a tap that it came and went between two frames
    _finger(pygame.FINGERUP, 4, 0.3, 0.6)
    engine.step(1)
    assert g.piece.rot == 0 and not g.hands.on


def test_the_buttons_are_quiet_for_whoever_leads(engine):
    g = _open(engine, device="touch")
    hud = g.view.hud
    engine.step(40)
    assert hud.touch_a > 0.95 and hud.led_a < 0.02
    g.led = True
    engine.step(120)
    assert hud.led_a > 0.95
    _finger(pygame.FINGERDOWN, 1, *(v / s for v, s in zip(hud.buttons["cw"].center, g.view.ui_size, strict=True)))
    engine.step(1)
    assert not g.led and g.vpressed == {"cw"} and not g.hands.on, "a button is a button"
    _finger(pygame.FINGERUP, 1, 0.5, 0.5)
    engine.step(1)


def test_what_a_finger_does_while_rows_burn_is_for_the_next_piece(engine):
    g = _open(engine, lines=12, grid=FOUR, piece=LONG, device="touch")
    g._hard_drop()
    assert g.state == "clear"
    g.moves = H.Moves(steps=-2, turns=[1], rows=3, drop=True)
    g._keep(1 / 60)
    assert g._kept == ["left", "left", "cw"], "but no drop: nobody has seen that piece yet"


def test_a_pause_lets_go_of_the_piece(engine):
    g = _open(engine, piece=("T", 0, 3, 4), device="touch")
    _finger(pygame.FINGERDOWN, 1, 0.3, 0.6)
    engine.step(1)
    assert g.hands.on
    engine.auto_pause()
    engine.step(2)
    _finger(pygame.FINGERUP, 1, 0.3, 0.6)
    engine.step(1)
    engine.pop()
    engine.step(3)
    assert engine.top is g and not g.hands.on and g.piece.rot == 0


# ---------------------------------------------------------------- what is remembered
def test_a_save_file_that_makes_no_sense_does_no_harm(classic):
    data = classic.storage.game_data("blockfall")
    data.update(runs="many", lines={MARATHON: -4}, fast={"seconds": True}, tips=[1, 2], told={"a": 1})
    classic.storage.game("blockfall")[f"best:{MARATHON}"] = "high"
    g = _play(classic)
    assert g.before is None and (g.far, g.fast, g.runs, g.told_before) == (0, 0, 0, [])
    g.lines, g.score = 31, 900
    g._die()
    assert data["lines"] == {MARATHON: 31} and data["told"] == [g.told] and g.beaten
    assert _play(classic).far == 31 and _play(classic, ULTRA).far == 0, "every mode for itself"


def test_runs_count_from_the_first_press(classic):
    for n in (1, 2, 3):
        classic.launch(INFO, MARATHON)
        g = classic.current_game
        classic.step(5)
        assert g.runs == n - 1 and not g.started
        _key(pygame.K_SPACE)
        classic.step(1)
        _key(pygame.K_SPACE, False)
        classic.step(1)
        assert g.started and classic.storage.game_data("blockfall")["runs"] == {MARATHON: n}


def test_the_shortest_day_is_kept_and_only_if_it_was_whole(classic):
    data = classic.storage.game_data("blockfall")
    for seconds, whole, kept in ((900.0, False, None), (1300.0, True, 1300), (1400.0, True, 1300), (1200.9, True, 1200)):
        g = _play(classic)
        g.run_time, g.lines = seconds, 150 if whole else 80
        g._end(whole, 1.0)
        assert data.get("fast") == (None if kept is None else {"seconds": kept})
    g = _play(classic, ULTRA)
    g.run_time = 120.0
    g._end(True, 1.0)
    assert data["fast"] == {"seconds": 1200}


def test_the_best_score_is_passed_once_and_said_once(engine, monkeypatch):
    heard = []
    monkeypatch.setattr(engine.audio, "play", lambda name, *a, **k: heard.append(name))
    g = _open(engine)
    g.score = 10**6
    engine.step(3)
    assert not g.passed, "the first one has nothing to pass"
    _know(engine, MARATHON, best=5000)
    g = _open(engine)
    g.score = 5000
    engine.step(3)
    assert not g.passed
    g.score = 5001
    heard.clear()
    engine.step(60)
    assert g.passed and g.view.hud.news.words == "Your best yet" and g.view.hud.news.below == "It was 5,000" and heard.count("bf_note") == 3
    heard.clear()
    g.score = 9000
    engine.step(200)
    assert g.view.hud.news is None and "bf_note" not in heard


# ---------------------------------------------------------------- what is said about a run
def _story(g, **what):
    """A run that is over, as somebody left it."""
    grid = what.pop("grid", ())
    for i, row in enumerate(grid):
        g.grid[L.ROWS - 1 - i] = [0 if c == "." else L.KINDS.index(c) + 1 for c in row]
    known = dict(lines=44, score=9000, pieces=110, holds=3, drops=100, backs=9, quads=2, run_time=300.0)
    for k, v in {**known, **what}.items():
        setattr(g, k, v)
    g.level = 1 + g.lines // 10
    g.beaten = g.score > (g.before or 0)
    return story.title(g), story.tip(g)


TOWER = ["I.........", *["I........."] * 7]
RUINS = ["IOT.ZJLI.O", "O.SZJ.IO.T", "TSZ.LI.T.S", "S.JLI.TS.Z", "IOTSZJLIO."]
WHOLE = dict(lines=150, run_time=1100.0)
ENDINGS = [                      # mode, what is known, how the run went, title, the beginning of the tip
    (MARATHON, {}, dict(lines=4, holds=0, quads=0), "Full before sunrise", "C puts a piece aside"),
    (MARATHON, dict(best=10**6), dict(lines=14), "Full at dawn", "16 more lines, and you would have seen noon."),
    (MARATHON, dict(best=10**6), dict(lines=59), "Full at noon", "1 more line, and you would have seen dusk."),
    (MARATHON, dict(best=10**6), dict(lines=62, grid=TOWER), "Full at dusk", "One column stood 8 rows over the others."),
    (MARATHON, dict(best=10**6), dict(lines=95), "Full under the northern lights", "At this speed, decide"),
    (MARATHON, dict(best=10**6), dict(lines=120, grid=RUINS), "Full among the stars", "11 gaps lay buried"),
    (MARATHON, dict(best=10**6), dict(lines=144), "So close to the end", "At this speed, decide"),
    (MARATHON, dict(best=10**6, lines=40), dict(lines=44, quads=0), "Further than ever", "Four rows at once are worth eight"),
    (MARATHON, dict(best=100, lines=80), dict(lines=44, drops=3), "Your best run yet", "Space drops a piece at once"),
    (MARATHON, dict(best=10**6), WHOLE, "From dawn to the stars", "18:20 is the time to beat."),
    (MARATHON, dict(best=10**6, fast=1000), WHOLE, "From dawn to the stars", "16:40 is the time to beat."),
    (MARATHON, dict(best=100, fast=1000), WHOLE, "Your brightest run yet", "16:40 is the time to beat."),
    (MARATHON, dict(best=100, fast=1200), WHOLE, "Faster than ever", "The time to beat was 20:00. Now it is 18:20."),
    (ULTRA, {}, dict(time_left=0.0, quads=0, run_time=120.0), "The sun is back", "Four rows at once are worth eight"),
    (ULTRA, dict(best=100), dict(time_left=0.0, run_time=120.0), "Your best two minutes", "Four rows after four rows"),
    (ULTRA, dict(best=100), dict(time_left=0.0, quads=1, run_time=120.0), "Your best two minutes", "That was 55 pieces a minute."),
    (ULTRA, dict(best=100), dict(time_left=31.5), "Full before the sun was back", "There were 0:31 left."),
]


@pytest.mark.parametrize(("mode", "known", "went", "title", "tip"), ENDINGS)
def test_a_run_is_called_what_it_was(classic, mode, known, went, title, tip):
    _know(classic, mode, **known)
    g = _play(classic, mode)
    g.input.last_device = "keyboard"
    got = _story(g, **went)
    assert got[0] == title and got[1].startswith(tip), got


def test_no_tip_is_given_twice_in_a_row(classic):
    for mode, went in ((MARATHON, dict(lines=14)), (MARATHON, dict(lines=95)), (MARATHON, WHOLE), (ULTRA, dict(time_left=0.0, run_time=120.0)), (ULTRA, dict(time_left=20.0))):
        said = []
        for _ in range(7):
            g = _play(classic, mode)
            _story(g, **went)
            g._end(False, 1.0)
            said.append(g.told)
        assert all(len(set(said[i:i + 3])) == 3 for i in range(5)), said


def test_what_a_grid_tells():
    grid = L.new_grid()
    assert story.heights(grid) == [0] * 10 and story.gaps(grid) == story.tower(grid) == 0
    grid[L.ROWS - 3][2] = 1
    assert story.heights(grid)[2] == 3 and story.gaps(grid) == 2 and story.tower(grid) == 3
    assert [story.hour_of(n) for n in (0, 29, 30, 149, 150, 400)] == [0, 0, 1, 4, 4, 4] and story.EACH == art3d.EACH
    assert (story.clock(0), story.clock(59.9), story.clock(600)) == ("0:00", "0:59", "10:00") and story.pace(40, 60) == 40 and story.pace(3, 0.2) == 0
    fours = [story.Clear(1.0, 4, False, 0), story.Clear(2.0, 1, False, 0), story.Clear(3.0, 3, False, 0)]
    assert story.in_fours(fours) == 50 and story.in_fours([]) == 0


def test_every_row_that_goes_is_written_down(engine):
    g = _open(engine, lines=28, grid=FOUR, piece=LONG)
    g.run_time = 61.0
    g._hard_drop()
    engine.step(60)
    assert g.clears == [story.Clear(61.0, 4, False, 0)] and g.lines == 32 and g.drops == 1
    g.clears += [story.Clear(70.0, 1, False, 1), story.Clear(75.0, 2, True, 1)]
    assert [(name, when, len(rows)) for name, when, _tone, rows in panels3d.sections(g)] == [("Dawn", "0:00", 1), ("Noon", "1:10", 2)]
    g = _open(engine, ULTRA)
    g.clears = [story.Clear(t, 1, False, 0) for t in (3.0, 29.9, 30.0, 95.0, 119.99)]
    assert [(name, len(rows)) for name, _when, _tone, rows in panels3d.sections(g)] == [("0:00", 2), ("0:30", 1), ("1:30", 2)]


# ---------------------------------------------------------------- hints
def _hint(engine, **went):
    g = _open(engine, lines=went.pop("lines", 0), device=went.pop("device", "keyboard"))
    known = dict(holds=1, drops=1, backs=1, quads=1, twists=1, pieces=60, led=True)
    for k, v in {**known, **went}.items():
        setattr(g, k, v)
    return g


LITTLE = [story.Clear(1.0, 1, False, 0)] * 5
HINTS = {"hand": dict(device="touch", led=False), "drop": dict(drops=0), "hold": dict(holds=0), "four": dict(quads=0, clears=LITTLE), "back": dict(backs=0), "twist": dict(lines=35, twists=0)}


@pytest.mark.parametrize("name", HINTS)
def test_a_hint_comes_when_it_helps_and_then_stops(engine, name):
    for run in range(4):
        g = _hint(engine, **HINTS[name])
        g.update(1 / 60)
        assert g.hint == "", "nobody is told anything in the first moments"
        g.hint_t = 0.0
        g.update(1 / 60)
        assert bool(g.hint) == (run < 2) and g.hinted == [name] * (run < 2), "in two runs, and never again"
    assert engine.storage.game_data("blockfall")["tips"] == {name: 2}
    if name != "hand":
        _forget(engine)
        g = _hint(engine, **HINTS[name])
        g.hint_t = 0.0
        g.update(1 / 60)
        assert g.hint
        g.holds = g.drops = g.backs = g.quads = g.twists = 1
        g.update(1 / 60)
        assert g.hint == "", "it has been done meanwhile"


def test_nobody_is_told_anything_while_it_is_close(engine):
    g = _hint(engine, holds=0)
    g.grid[L.ROWS - story.SAFE - 1][0] = 1
    g.hint_t = 0.0
    g.update(1 / 60)
    assert g.hint == "" and not g.hinted
    g.grid[L.ROWS - story.SAFE - 1][0] = 0
    g.hint_t = 0.0
    g.update(1 / 60)
    assert g.hint


def test_a_run_of_somebody_who_knows_it_all_has_no_hints(engine):
    g = _hint(engine)
    assert story.hints(g) == []


# ---------------------------------------------------------------- what is written, and where
class _Said:
    """Every word the interface writes in a frame, with the box it takes."""

    def __init__(self, monkeypatch):
        self.boxes = []
        real = Canvas.text

        def text(c, words, x, y, size=24.0, color=(238, 238, 242), *a, **k):
            box = real(c, words, x, y, size, color, *a, **k)
            if words and (len(color) < 4 or color[3] > 8):
                self.boxes.append((str(words), box, size))
            return box

        monkeypatch.setattr(Canvas, "text", text)

    def now(self, app, dt=1 / 60, steps=1):
        for _ in range(steps):
            self.boxes.clear()
            app.step(1, dt)
        return {w for w, _box, _size in self.boxes}

    def panel(self):
        """What the panel says about a run: it is written last."""
        first = next(i for i, (w, _box, _size) in enumerate(self.boxes) if "   ·   " in w)
        return self.boxes[first:]


def _window(engine, monkeypatch, ui):
    monkeypatch.setattr(type(engine.engine.gfx), "ui_size", ui, raising=False)


def _apart(a, b, by=0.0):
    (x, y, w, h), (x2, y2, w2, h2) = a, b
    return x + w <= x2 + by or x2 + w2 <= x + by or y + h <= y2 + by or y2 + h2 <= y + by


def _tidy(boxes, ui, within=None):
    """Everything is said to its end, inside the window, not on top of anything else, and large enough to be read."""
    assert boxes
    left, top, w, h = within or (0, 0, *ui)
    for i, (said, (x, y, bw, bh), size) in enumerate(boxes):
        assert not said.endswith("…") and size >= 9.0, (said, size, ui)
        assert x >= left + 1 and y >= top - 1 and x + bw <= left + w - 1 and y + bh <= top + h + 30, (said, ui)
        for said2, other, _size in boxes[i + 1:]:
            assert _apart((x, y, bw, bh), other, 2.0), (said, said2, ui)


def _field(v):
    (x0, y1), (x1, y0) = v.screen(-art3d.SIDE, art3d.SILL), v.screen(art3d.SIDE, art3d.TOP)
    return x0, y0, x1 - x0, y1 - y0


@pytest.mark.parametrize("ui", WINDOWS)
@pytest.mark.parametrize("device", DEVICES)
def test_what_is_said_before_a_run_fits_every_window(engine, monkeypatch, ui, device):
    """For somebody new, and with the longest there is to say to anybody else. The buttons keep off it."""
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for mode in INFO.modes:
        for new in (True, False):
            _forget(engine)
            if not new:
                _know(engine, mode, best=1234560, runs=40, lines=119 if mode == MARATHON else 88, fast=1263)
            g = _open(engine, mode, started=False, device=device)
            words = said.now(engine, 1 / 30, 20)
            assert mode in words and ("1,234,560" in words) == (not new) and ({"A", "row"} <= set(" ".join(words).split())) == new
            assert {w for pair in panels3d.keys(device) for w in pair} <= words | {"Turn"}
            _tidy(said.boxes, ui)
            x, y, w, h = _field(g.view)
            inside = [b for _w, b, _s in said.boxes if x < b[0] < x + w and b[1] < y + h]
            assert len(inside) > 5 and all(bx + bw < x + w - 3 and by > y and by + bh < y + h for bx, by, bw, bh in inside)
            start = next(b for t, b, _s in said.boxes if t in ("Press any key to start", "Click to start", "Touch to start", "Press any button"))
            assert start[1] + start[3] + 14 < y + h - 2 * w / L.COLS, "the shadow of the piece below it is to be seen"


@pytest.mark.parametrize("ui", WINDOWS)
def test_nothing_lies_on_anything_while_the_stones_fall(engine, monkeypatch, ui):
    """The largest numbers there are, news, a hint, plates and buttons: beside the field, under it, and never in front of it."""
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    _know(engine, MARATHON, best=9876540)
    _know(engine, ULTRA, best=9876540)
    for mode in INFO.modes:
        g = _open(engine, mode, lines=143, device="touch")
        v = g.view
        g.score, g.run_time, g.combo, g.b2b, g.hold_kind = 1888880, 4321.0, 12, True, "I"
        v.hud.score = float(g.score)
        monkeypatch.setattr(g, "_control", lambda _dt: None)
        for what in ("news", "hint", "gain"):
            v.hud.news, v.hud.then, v.hud.gain = None, [], None
            if what == "news":
                v.event("award", label="T-spin double", points=123456, b2b=True, combo=12)
                v.event("level")
                v.hud.gain = None
            elif what == "gain":
                v.hud.gain = [123456, 0.0]
            g.hint, g.hint_t, g.hinted = (max((w for tips in map(story.hints, _everybody(g)) for _n, w in tips), key=len), 5.0, ["x"]) if what == "hint" else ("", 9.0, [])
            monkeypatch.setattr(g, "_teach", lambda _dt: None)
            words = said.now(engine, 1 / 60, 40)
            assert {"1,888,880", "Combo x12", "Hold", "Next"} <= words and ({"Back-to-back x1.5"} <= words or {"Back-to-back", "x1.5"} <= words)
            plate = 0.94 * v.hud.per - 10
            assert all(b[2] <= plate for w, b, _s in said.boxes if w in ("Combo x12", "Back-to-back x1.5", "Back-to-back", "x1.5"))
            assert ("T-spin double" in words) == (what == "news") and ("+123,456" in words) == (what == "gain")
            _tidy(said.boxes, ui)
            field = _field(v)
            assert all(_apart(b, field) for _w, b, _s in said.boxes)
            buttons = [tuple(r) for n, r in v.hud.buttons.items()]
            under = [b for w, b, _s in said.boxes if b[1] > field[1] + field[3] and w not in hud3d.NAMES.values() and w != "Turn"]
            assert (what == "gain") or under and all(_apart(b, r) for b in under for r in buttons)


def _everybody(g):
    """Somebody who has never done any of it, with every device."""
    from types import SimpleNamespace

    return [SimpleNamespace(grid=L.new_grid(), input=SimpleNamespace(last_device=d), led=False, pieces=99, drops=0, holds=0, backs=0, quads=q, twists=0, level=9, clears=LITTLE)
            for d in DEVICES for q in (0, 1)]


def _over(engine, mode=MARATHON, device="keyboard", won=False, rows=71, full=0.2, seed=3, **known):
    """A long run that has just ended, with its history."""
    _know(engine, mode, **known)
    g = _open(engine, mode, lines=rows, device=device, grid=RUINS)
    rng, n = random.Random(seed), 0
    while n < rows:
        k = min(rows - n, 4 if rng.random() < full else rng.choice((1, 1, 2, 3)))
        g.clears.append(story.Clear(118.0 * n / rows if mode == ULTRA else 7.0 * n, k, k == 2 and rng.random() < 0.4, story.hour_of(n)))
        n += k
    g.quads, g.twists, g.best_combo, g.pieces, g.score = sum(c.rows == 4 for c in g.clears), sum(c.spin for c in g.clears), 4, rows * 3, 118300 * (1 + rows // 100)
    g.run_time = 119.0 if mode == ULTRA else 7.0 * rows
    if mode == ULTRA:
        g.time_left = 0.0 if won else 1.0
    g._finish() if won else g._die()
    return g


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_panel_at_the_end_fits_every_window(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for mode, rows, won, full, known in ((MARATHON, 71, False, 0.2, dict(best=96400, lines=58)), (MARATHON, 150, True, 0.0, dict(best=9876540, lines=150, fast=600)),
                                         (MARATHON, 0, False, 0.0, {}), (ULTRA, 88, True, 0.3, dict(best=500, lines=120)), (MARATHON, 33, False, 0.0, dict(best=10**7, lines=140))):
        _forget(engine)
        g = _over(engine, mode, won=won, rows=rows, full=full, **known)
        while g.over_t < bf.SKIP_AFTER + 0.5:
            engine.step(1, 1 / 30)
        words = said.now(engine)
        box = panels3d.place(g.view.hud)
        assert box[0] >= 8 and box[0] + box[2] <= ui[0] - 8 and box[1] >= 20 and box[1] + box[3] <= ui[1] - 24
        assert {g.ending[0], "ROW BY ROW", str(rows), f"{g.score:,}", "Press a key to go on, R to play again"} <= words and g.ending[1] in " ".join(w for w, _b, _s in said.panel())
        _tidy(said.panel(), ui, box)
        assert ("Dawn" in words) == (mode == MARATHON and rows > 0) and ("Not one row was full. The next one will be." in words) == (rows == 0)
        s = 15.0 if box[3] < 800 else 12.5              # the small window keeps its place to itself
        small = (box[0] + box[2] - (50 if s == 15.0 else 42) - 10 * s - 7, box[1] + (46 if s == 15.0 else 44) - 7, 10 * s + 14, 20 * s + 14)
        assert all(_apart(b, small) for _w, b, _s in said.panel())


def test_the_chart_has_a_pane_for_every_row(engine, monkeypatch):
    g = _over(engine, rows=71)
    while g.over_t < bf.SKIP_AFTER:
        engine.step(1, 1 / 30)
    panes, real = [], Canvas.rect
    monkeypatch.setattr(Canvas, "rect", lambda c, x, y, w, h, color, *a, **k: (panes.append((x, y, w, h, tuple(color))), real(c, x, y, w, h, color, *a, **k))[1])
    engine.step(1)
    tones = {art3d.LOOKS[k].sun[1]: k for k in art3d.HALLS}
    x, y, w, h = panels3d.place(g.view.hud)
    in_chart = [p for p in panes if p[4][:3] in tones and p[1] > y + h * 0.6 and p[3] > 20]
    assert len(in_chart) == 71 and sorted({tones[p[4][:3]] for p in in_chart}) == ["dawn", "dusk", "noon"]
    assert all(x < p[0] and p[0] + p[2] < x + w for p in in_chart)


def test_trophies_are_told_where_nothing_else_is(engine, monkeypatch):
    for ui in WINDOWS:
        _window(engine, monkeypatch, ui)
        g = _over(engine)
        engine.toasts.items.clear()
        for name in ("Row cleared", "Four at once"):
            engine.toast(name, icon="trophy", label="Trophy") if hasattr(engine, "toast") else None
        while g.over_t < bf.SKIP_AFTER:
            engine.step(1, 1 / 30)
        _x, y, _w, h = panels3d.place(g.view.hud)
        assert 0 <= g.toast_low <= ui[1] - y - h, ui


def test_with_reduced_motion_everything_is_simply_there(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, calm=True, started=False, device="touch")
    said.now(engine)
    before = list(said.boxes)
    said.now(engine, 1 / 30, 25)
    assert before == said.boxes, "nothing comes, goes or swells before the first piece"
    g = _open(engine, calm=True, lines=12, grid=FOUR, piece=LONG)
    said.now(engine)
    g._hard_drop()
    said.now(engine)
    first = {w: b for w, b, _s in said.boxes}
    assert "Quad" in first and f"{g.score:,}" in first
    said.now(engine, 1 / 60, 6)
    now = {w: b for w, b, _s in said.boxes}
    assert all(np.allclose(now[w], first[w], atol=0.01) for w in ("Quad", f"{g.score:,}"))
    engine.settings["reduced_motion"] = True
    g = _over(engine)
    engine.settings["reduced_motion"] = True
    while g.over_t < panels3d.FROM + 0.04:
        engine.step(1)
    assert {g.ending[0], f"{g.score:,}", "71"} <= said.now(engine), "all at once"
    g._tell("hand", at=(300.0, 300.0))
    assert not g.view.hud.marks


def test_news_are_as_large_as_what_they_are_about(engine):
    hud = _open(engine).view.hud
    sizes = []
    for label in ("Single", "Double", "Triple", "T-spin double", "Quad", "All clear"):
        hud.event("award", label=label, points=100, b2b=False, combo=0)
        sizes.append(hud.news.size)
    assert sizes == sorted(set(sizes))
    hud.event("level")
    assert hud.news.below == "+100   Level 1"


def test_the_last_ten_lines_are_announced_once(engine):
    g = _open(engine, lines=137, grid=[*FOUR, "II....OO.."], piece=LONG)
    g._hard_drop()
    engine.step(1)
    assert [n.words for n in g.view.hud.then] == ["The last ten lines"] and g.lines == 141
    said = []
    for _ in range(400):
        engine.step(1)
        if g.view.hud.news is not None and g.view.hud.news.words not in said:
            said.append(g.view.hud.news.words)
    assert said == ["Quad", "The last ten lines"]


# ---------------------------------------------------------------- from the end to the results, or to the next run
def _tap(engine, key=pygame.K_RETURN):
    _key(key)
    engine.step(1)
    _key(key, False)
    engine.step(1)


def test_a_press_goes_on_but_not_by_accident(engine):
    g = _over(engine)
    engine.step(60)
    _tap(engine)                                        # (still busy with the last piece)
    engine.step(10)
    assert engine.top is g
    while g.over_t < bf.SKIP_AFTER + 0.05:
        engine.step(1)
    _tap(engine)
    engine.step(2)
    assert engine.top is not g and g.over


def test_it_goes_on_by_itself(engine):
    g = _over(engine)
    seconds = 0.0
    while engine.top is g and seconds < 20:
        engine.step(1, 1 / 30)
        seconds += 1 / 30
    assert seconds == pytest.approx(bf.LOOK_FOR, abs=0.3)


def test_r_begins_again_without_the_results(engine):
    g = _over(engine)
    engine.step(60)
    _tap(engine, pygame.K_r)
    engine.step(3)
    assert engine.current_game is not g and engine.top is engine.current_game and not engine.current_game.over


def test_the_classic_window_goes_on_as_it_always_did(classic):
    g = _play(classic)
    g._die()
    title, tip = g.ending
    seconds = 0.0
    while classic.top is g and seconds < 20:
        classic.step(1)
        seconds += 1 / 60
    assert seconds < 2.5 and g._results is None and title == "Full before sunrise" and tip


def test_both_windows_say_the_same(classic, engine):
    for mode, known, went, _title, _tip in ENDINGS:
        said = []
        for a in (classic, engine):
            _forget(a)
            _know(a, mode, **known)
            g = _play(a, mode) if a is classic else _open(a, mode)
            g.input.last_device = "keyboard"
            said.append(_story(g, **went))
        assert said[0] == said[1]


# ---------------------------------------------------------------- the controls and the launcher
def test_the_help_names_a_way_for_every_device():
    text = " ".join(f"{a} {b}" for a, b in INFO.controls)
    assert all(word in text for word in ("Left", "Space", "Pad A", "Pad X", "Drag", "Tap", "Flick", "Drop", "Hold", "Turn"))
    assert len(INFO.controls) <= 8


def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.blockfall as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    art = render_thumbnail(INFO, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(INFO, (320, 180), 1.0)             # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()


def test_the_staged_moments_are_what_they_say(engine, tools, monkeypatch):
    stage = tools.Stager(engine, INFO, True)
    monkeypatch.setattr(stage, "shown", lambda: None)
    for name in ("first", "later", "hint", "plates", "lost"):
        getattr(stage, name)()
        g, hud = stage.g, stage.g.view.hud
        if name in ("first", "later"):
            assert not g.started and hud.ready_a > 0.95 and (g.runs < panels3d.NEW) == (name == "first")
        elif name == "hint":
            assert g.hint.startswith("C puts") and hud.hint_a > 0.9
        elif name == "plates":
            assert min(hud.combo_a, hud.again_a) > 0.9
        else:
            assert g.over_t > bf.SKIP_AFTER and g.beaten and sum(c.rows for c in g.clears) == g.lines == 71
    assert math.isfinite(hud.lift)
    engine.back_to_hub()
