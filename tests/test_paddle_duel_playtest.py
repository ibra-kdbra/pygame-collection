"""What the measurements of Paddle Duel changed: opponents whose mistakes come from what you make them do, balls off the end of a paddle
that are worth it, words at the end that aren't those of the last match, a trophy that can be won, and a gamepad for each player."""

import importlib.util
import math
import random
import statistics
from pathlib import Path

import pygame
import pytest

from arcadium.core.input import IN_USE, PUT_AWAY, Input
from arcadium.games.base import by_id
from arcadium.games.paddle_duel import cpu as cpus
from arcadium.games.paddle_duel import game as pd

from . import test_paddle_duel_interface as kit
from .test_paddle_duel_3d import EASY, FIELD, HARD, TWO, USUAL, _open

table, engine, classic = kit.table, kit.engine, kit.classic               # the same window, and somebody who has never played this
INFO = by_id("paddle_duel")
MODES = (EASY, USUAL, HARD)
TOOL = Path(__file__).resolve().parents[1] / "tools" / "paddle_duel_playtest.py"


def _match(app, mode=USUAL, seed=5):
    g = kit._play(app, mode)
    g._sounds = lambda _dt: None
    g._keyboard_axes = lambda: (0.0, 0.0)
    g.dice.seed(seed)
    if g.cpu:
        g.cpu.dice = random.Random(seed + 1)
    return g


def _shot(g, off=0.0, spin=0.0, y=390.0, speed=700.0):
    """You hit the ball: with the middle of your paddle (0) or towards one of its ends (-1, 1), and curved or not."""
    b = g.ball
    g.state, g.rally, g.ph = "play", 3, float(pd.PADDLE_H)
    g.paddle_y[0] = y
    g.paddle_vy[0] = spin * pd.PLAYER_SPEED
    b.vx, b.vy, b.spin, b.drive = -speed / pd.SPEEDUP, 0.0, 0.0, 1.0
    b.x, b.y = g.paddle_x(0) + 18.0, y + off * (g.ph / 2 + pd.BALL_R)
    g._paddle_hit(0)
    g.paddle_vy[0] = 0.0


def _missed(g, dt=1 / 60) -> bool:
    """Whether he gets to it."""
    points, rally = sum(g.scores), g.rally
    for _ in range(int(4 / dt)):
        g.update(dt)
        if g.rally > rally or sum(g.scores) > points:
            break
    g.scores = [0, 0]
    g.points.clear()
    return g.rally == rally


def _misses(g, n=260, **shot) -> float:
    """How many of so many such balls get past him, from anywhere on your side and either way."""
    got, rnd = 0, random.Random(2)
    for _ in range(n):
        g.paddle_y[1], g.paddle_vy[1], g.cpu.tired = rnd.uniform(330.0, 450.0), 0.0, 0.0
        _shot(g, y=rnd.uniform(220.0, 560.0), **{k: v * rnd.choice((-1, 1)) for k, v in shot.items()})
        got += _missed(g)
    return got / n


# ---------------------------------------------------------------- what a hit is worth
def test_a_good_hit_gets_past_him_more_often_than_a_plain_one(classic):
    """Before, a curve or a hit with the end of the paddle won no more points than any other."""
    was = 1.0
    for mode in MODES:
        g = _match(classic, mode)
        plain, end, curve = _misses(g), _misses(g, off=0.8), _misses(g, off=0.1, spin=0.9)
        assert plain < was and curve > plain + 0.05 and end > plain, (mode, plain, end, curve)
        if mode != EASY:
            assert curve > 2.5 * plain, (mode, plain, curve)
        was = plain
    assert was < 0.03, "a straight ball hardly ever gets past the Maestro"


def test_running_tires_him_and_a_new_rally_finds_him_rested():
    class Ball:
        x, y, vx, vy, spin = 150.0, 390.0, 800.0, 0.0, 0.0

    def rally(way):
        c = cpus.Cpu(2, random.Random(3))
        for n in range(1, 8):
            c.reroll(390.0, 390.0, n)
            c._read(Ball, 1140.0, 390.0 + way, 60.0, 130.0, 650.0)
        return c

    assert rally(100.0).tired == 0.0, "a few steps tire nobody"
    c = rally(230.0)
    assert c.tired > 1.0
    c.reroll(390.0, 390.0, 0)
    assert c.tired == 0.0 and c.unread


def test_he_uses_the_ends_of_his_paddle_only_as_far_as_he_is_sure():
    class Ball:
        x, y, vx, vy, spin = 150.0, 390.0, 800.0, 0.0, 0.0

    c = cpus.Cpu(2, random.Random(3))
    bold = []
    for half in (56.0, 25.0):
        got = []
        for _ in range(60):
            c.reroll(200.0, 390.0, 1)
            c._read(Ball, 1140.0, 390.0, half, 130.0, 650.0)
            got.append(abs(c.contact))
        bold.append(max(got))
        assert max(got) <= max(0.0, 1.0 - cpus.SURE * c.error / half) + 1e-9
    assert bold[0] > 0.5 > bold[1], "with less of a paddle left, he plays it safe"


@pytest.mark.parametrize("fps", [20, 30, 60, 144, 240])
def test_the_maestro_curves_the_ball_himself_on_every_computer(classic, monkeypatch, fps):
    """And he still meets it: his swing ends where he meant to be."""
    monkeypatch.setattr(cpus, "SLICE", (0.0, 0.0, 1.0))
    g = _match(classic, HARD)
    spins, missed = [], 0
    for i in range(60):
        g.paddle_y[1], g.paddle_vy[1], g.cpu.tired = float(FIELD.centery), 0.0, 0.0
        _shot(g, off=0.3 * math.sin(i))
        lost = _missed(g, 1 / fps)
        missed += lost
        if not lost:
            spins.append(g.ball.spin)
    assert missed <= 3 and statistics.median(map(abs, spins)) > pd.SWIPE and min(spins) < 0 < max(spins)


def test_only_he_does_that(classic):
    for mode, often in ((EASY, 0.0), (USUAL, 0.0), (HARD, cpus.SLICE[2])):
        c = cpus.Cpu(pd.LEVELS[mode], random.Random(8))
        n = 0
        for _ in range(400):
            c.reroll(300.0, 390.0, 2)
            n += c.slice != 0.0
        assert abs(n / 400 - often) < 0.07 and (n > 0) == (often > 0), mode


def test_a_steep_ball_is_not_late(classic):
    """It has further to go. Off the end of a paddle it flies that much faster, and so he has no more time for it."""
    g = _match(classic)
    across = []
    for off in (0.0, 0.4, 0.7, 1.0):
        _shot(g, off=off)
        across.append(g.ball.vx)
        assert abs(g.ball.speed / g.ball.drive - 700.0) < 1e-6 and g.ball.drive >= 1.0
    assert min(across[:3]) > 0.93 * across[0] and across[3] > 0.75 * across[0]


def test_an_angle_makes_one_ball_faster_and_not_the_rally(classic):
    paces = []
    for offs in ((0.0,) * 24, (0.95,) * 23 + (0.0,)):
        g = _match(classic, TWO)
        g._launch()
        for n, off in enumerate(offs):
            side = n % 2
            b = g.ball
            g.paddle_y = [390.0, 390.0]
            b.x, b.y = g.paddle_x(side), 390.0 + off * (g.ph / 2 + pd.BALL_R)
            g._paddle_hit(side)
            assert b.speed <= pd.BALL_HARD_MAX + 1e-6
        paces.append(g.ball.speed)
    assert abs(paces[0] - paces[1]) < 1e-6 and paces[0] > pd.BALL_MAX


def test_easy_begins_a_rally_more_gently(classic):
    for mode, speed in ((EASY, pd.BALL_EASY), (USUAL, pd.BALL_START), (HARD, pd.BALL_START), (TWO, pd.BALL_START)):
        g = _match(classic, mode)
        g.ball.drive = 1.4
        g._launch()
        assert abs(g.ball.speed - speed) < 1e-6 and g.ball.drive == 1.0
    assert pd.BALL_EASY < pd.BALL_START


def test_he_needs_a_moment_for_every_serve(classic):
    """After a point he had lost, he saw the next one at once."""
    for mode in MODES:
        g = _match(classic, mode)
        _shot(g, off=1.0)
        g.ball.x, g.paddle_y[1] = FIELD.right - 20.0, 200.0
        while g.state == "play":
            g.update(1 / 60)
        assert g.scores == [1, 0] and g.serve_dir > 0
        g._reset_ball()
        g._launch()
        seen = []
        for _ in range(8):                              # (the picture still stands for a moment)
            g.update(1 / 60)
            seen.append(g.cpu.wait)
        assert max(seen) > cpus.REACT[g.cpu.level] - 0.02 and g.cpu.was_toward and seen[-1] < seen[-2]


# ---------------------------------------------------------------- what is said at the end
@pytest.mark.parametrize(("mode", "words"), [(HARD, "P3 P3 " + "p9 " * 7), (HARD, "P3 P3 P3 " + "p3 " * 7), (USUAL, "p3 p3 p3 p3 " + "P3 " * 7), (HARD, "P3 " * 7), (EASY, "P3 " * 7), (USUAL, "p3 p3 p3 p3 C3 C5 C4 P3 E3 E4 E5"), (EASY, "p3 p3 C3 C5 C4 P3 E3 E4 E5")])
def test_the_same_words_do_not_come_after_every_match(classic, mode, words):
    said = []
    for _ in range(9):
        g = kit._play(classic, mode)
        g.returns, g.curved, g.ended = 20, 5, 6
        kit._story(g, words, 60.0)
        said.append(g.told)
        assert g._results["subtitle"] == g.ending()[1] == g.ending()[1], "and they don't change while they are read"
    assert all(a != b != c != a for a, b, c in zip(said, said[1:], said[2:], strict=False)), said


@pytest.mark.parametrize("told", [None, 7, "shrink", {"a": 1}, [1, None], ["shrink", 3, "hair", "rival"]])
def test_whatever_the_save_file_holds(classic, told):
    classic.storage.game_data("paddle_duel")["told"] = told
    g = kit._play(classic, HARD)
    kit._story(g, "p9 " * 7, 20.0)
    assert g.told and classic.storage.game_data("paddle_duel")["told"][-1] == g.told


def test_the_first_win_is_a_moment_of_its_own(classic):
    said = []
    for words in ("P3 P3 " + "p3 " * 7, "p3 p3 p3 " + "P3 " * 7, "p3 p3 p3 " + "P3 " * 7):
        g = kit._play(classic, HARD)
        kit._story(g, words, 60.0)
        said.append(g._results["subtitle"])
    assert said[1] == "Your first win against the CPU." and said[2] == "7–3: the fewer points you leave, the better it counts."


def test_a_clean_sheet_can_be_won_against_the_second_best_too(classic, monkeypatch):
    got = []
    for mode in MODES:
        g = kit._play(classic, mode)
        monkeypatch.setattr(g, "unlock", lambda what, mode=mode: got.append((mode, what)))
        kit._story(g, "P3 " * 7)
    assert {m for m, what in got if what == "clean_sheet"} == {USUAL, HARD} and {m for m, what in got if what == "hard_win"} == {HARD}
    says, = (a.description for a in INFO.achievements if a.id == "clean_sheet")
    assert all(m in says for m in (USUAL, HARD)) and EASY not in says


# ---------------------------------------------------------------- gamepads
def _stick(inp, which, y, axis=1):
    inp.process(pygame.event.Event(pygame.CONTROLLERAXISMOTION, instance_id=which, axis=axis, value=int(y * 32767)))


def _button(inp, which, button, down=True):
    inp.process(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN if down else pygame.CONTROLLERBUTTONUP, instance_id=which, button=button))


def _unplug(app_or_input, which):
    e = pygame.event.Event(pygame.CONTROLLERDEVICEREMOVED, instance_id=which)
    getattr(app_or_input, "handle_event", getattr(app_or_input, "process", None))(e)


def test_every_gamepad_has_a_state_of_its_own_and_a_game_for_one_hears_them_all():
    inp = Input()
    _stick(inp, 4, 0.9)
    _stick(inp, 9, -0.1)
    assert inp.axes[1] == pytest.approx(0.9, abs=1e-3), "one that lies on the table doesn't hold the other one back"
    assert inp.seated(0) is inp.pads[4] and inp.seated(1) is None, "and it is nobody's"
    _button(inp, 4, 0)
    _button(inp, 9, 0)
    _button(inp, 4, 0, down=False)
    assert 0 in inp.held_pad and not inp.seated(0).held and inp.seated(1).held == {0} and inp.seated(1).axes[1] == pytest.approx(-0.1, abs=1e-3)
    _button(inp, 9, 0, down=False)
    assert not inp.held_pad
    _button(inp, 9, 12)
    inp.release_all()
    assert not inp.held_pad and inp.axes == [0.0] * 6 and not any(p.held or any(p.axes) for p in inp.pads.values())
    inp.process(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, button=3))
    assert 3 in inp.held_pad


def test_an_unplugged_gamepad_lets_go_of_everything():
    inp = Input()
    _stick(inp, 1, 1.0)
    _button(inp, 1, 12)
    assert inp.held("down") and inp.axis()[1] > 0.9
    _unplug(inp, 1)
    assert not inp.held("down") and inp.axis() == (0.0, 0.0) and not inp.pads
    _unplug(inp, 1)
    _unplug(inp, 77)


def test_a_gamepad_comes_back_to_its_seat():
    inp = Input()
    for which in (3, 5, 8):
        _button(inp, which, 0)
    _unplug(inp, 3)
    assert inp.seated(0) is None and inp.seated(1) is inp.pads[5]
    _button(inp, 12, 0)                                 # (the same one, plugged in again, has another number)
    assert inp.seated(0) is inp.pads[12]
    _unplug(inp, 12)
    inp.seat_pads()
    assert [inp.seated(n) for n in range(3)] == [inp.pads[5], inp.pads[8], None]
    inp.clock += PUT_AWAY + 1.0
    _button(inp, 8, 0)
    inp.seat_pads()
    assert [inp.seated(n) for n in range(2)] == [inp.pads[8], None], "nobody has touched the other one for minutes"
    _button(inp, 5, 0)
    assert inp.seated(1) is inp.pads[5]


class _Motor:
    def __init__(self):
        self.felt = []

    def rumble(self, low, high, ms):
        self.felt.append((round(low, 3), round(high, 3), ms))


def _two_pads(app):
    """Two people with a gamepad each."""
    app.input.pads.clear()
    app.input._controllers.clear()
    motors = {}
    for which in (21, 22):
        motors[which] = app.input._controllers[which] = _Motor()
        _button(app.input, which, 0)
        _button(app.input, which, 0, down=False)
    app.launch(INFO, TWO)
    return app.current_game, *motors.values()


@pytest.fixture
def unplugged(classic):
    yield classic
    classic.input.pads.clear()
    classic.input._controllers.clear()


def test_two_people_play_with_a_gamepad_each(unplugged):
    g, *_ = _two_pads(unplugged)
    inp = unplugged.input
    _stick(inp, 21, -0.8)
    _stick(inp, 22, 0.6)
    assert g.two_pads and g._keyboard_axes() == pytest.approx((-0.8, 0.6), abs=1e-3)
    _stick(inp, 21, 0.0)
    _button(inp, 22, pygame.CONTROLLER_BUTTON_DPAD_UP)
    _stick(inp, 22, 0.0)
    assert g._keyboard_axes() == (0.0, -1.0)
    inp.held_keys.add(pygame.K_s)
    assert g._keyboard_axes() == (1.0, -1.0), "and the keys go on working"
    inp.held_keys.clear()
    _unplug(inp, 21)
    assert g._keyboard_axes() == (0.0, -1.0), "the other one doesn't change sides during a match"
    g.restart()
    g = unplugged.current_game
    assert g._keyboard_axes() == (0.0, -1.0), "nor in one that is started again"
    _button(inp, 30, pygame.CONTROLLER_BUTTON_DPAD_DOWN)
    assert g._keyboard_axes() == (1.0, -1.0), "and the first player's is back"
    _unplug(inp, 30)
    unplugged.launch(INFO, TWO)
    assert unplugged.current_game._keyboard_axes() == (-1.0, 0.0), "but whoever comes from the menu alone is the first player"


def test_with_one_gamepad_everything_is_as_it_was(unplugged):
    """A second one that lies there makes no difference."""
    inp = unplugged.input
    inp.pads.clear()
    _stick(inp, 4, 0.05)
    for mode in (USUAL, TWO):
        unplugged.launch(INFO, mode)
        g = unplugged.current_game
        _stick(inp, 5, 0.7)
        assert not g.two_pads and g._keyboard_axes() == pytest.approx((0.7, 0.0), abs=1e-3)


def test_each_player_feels_what_happens_to_them(unplugged):
    g, one, two = _two_pads(unplugged)
    g._sounds = lambda _dt: None

    def felt(kind, k=1.0):
        low, high, ms, _w = pd.RUMBLE[kind]
        return round(low * k, 3), round(high * k, 3), ms

    g.state, g.rally = "play", 1
    g._paddle_hit(1)
    assert not one.felt and len(two.felt) == 1 and two.felt[0][2] == pd.RUMBLE["hit"][2]
    g._felt = [[0, 0.0], [0, 0.0]]
    kit._score(g, 0)
    assert one.felt[-1] == felt("point") and two.felt[-1] == felt("against")
    g._felt = [[0, 0.0], [0, 0.0]]
    g.scores = [3, 6]
    kit._score(g, 1)
    assert one.felt[-1] == felt("lost") and two.felt[-1] == felt("won")


def test_the_match_waits_if_a_gamepad_in_use_is_unplugged(unplugged):
    g, *_ = _two_pads(unplugged)
    g.state = "play"
    unplugged.input.clock += IN_USE + 1.0
    _unplug(unplugged, 22)
    assert unplugged.top is g, "nobody has touched that one for a while"
    _button(unplugged.input, 21, 0)
    _unplug(unplugged, 21)
    assert unplugged.top is not g and g in unplugged.stack


def test_the_start_names_both_gamepads(engine, monkeypatch):
    g = _open(engine, TWO)
    try:
        engine.input.last_device = "gamepad"
        assert dict(g.view.hud.keys())["Left stick"] == "Player 1"
        for which in (1, 2):
            _button(engine.input, which, 0)
        assert g.view.hud.keys() == [("Gamepad 1", "Player 1"), ("Gamepad 2", "Player 2")]
    finally:
        engine.input.pads.clear()
        engine.input.release_all()
        engine.input.last_device = "keyboard"


# ---------------------------------------------------------------- the measuring tool
@pytest.fixture(scope="module")
def tool():
    spec = importlib.util.spec_from_file_location("paddle_duel_playtest", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    yield mod
    mod._APP.clear()


def test_made_up_players_play_the_same_match_twice(tool):
    a, b = (tool.play((USUAL, "average", 3, (("how", "keys"),))) for _ in range(2))
    assert a == b and a["over"] and max(a["scores"]) == 7 and len(a["points"]) == sum(a["scores"]) and 30 < a["time"] < 600
    assert sum(a["shots"].values()) == a["returns"]


def test_better_players_do_better_and_harder_opponents_are_harder(tool):
    def points(mode, who, n=6):
        return statistics.mean(r["scores"][0] - r["scores"][1] for r in (tool.play((mode, who, s, ())) for s in range(n)))

    assert points(USUAL, "expert") > points(USUAL, "average") > points(USUAL, "novice")
    assert points(EASY, "average") > points(USUAL, "average") > points(HARD, "average")
