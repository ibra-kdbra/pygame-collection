"""Regression tests for the Paddle Duel rework: CPU tiers, rally pressure, real spin, shorter dead time."""

import math
import random

from arcadium.games.base import by_id
from arcadium.games.paddle_duel import cpu as cpumod
from arcadium.games.paddle_duel import game as pd

INFO = by_id("paddle_duel")


def _scene(app, mode="Vs CPU"):
    app.launch(INFO, mode)
    app.step(2)
    return app.current_game


def test_modes_and_cpu_tiers(app):
    assert INFO.modes == ["Vs CPU Easy", "Vs CPU", "Vs CPU Hard", "2 Players"]
    levels = [_scene(app, m).cpu.level for m in INFO.modes[:3]]
    assert levels == [0, 1, 2]
    assert _scene(app, "2 Players").cpu is None
    app.back_to_hub()


def test_cpu_tiers_get_better_in_every_way():
    easy, mid, hard = (cpumod.Cpu(i) for i in range(3))
    assert easy.react >= 0.3 > mid.react > hard.react
    assert easy.error >= 60 > mid.error > hard.error
    assert easy.max_speed <= 420 < mid.max_speed < hard.max_speed


def test_easy_cpu_reads_the_shot_late(app):
    game = _scene(app, "Vs CPU Easy")
    cpu = game.cpu

    class Ball:
        x, y, vx, vy = 640.0, 200.0, 500.0, 0.0

    cpu.update(0.016, Ball, 1100, 360, 56, 130, 650, 380, True)
    # the shot has just left the human paddle: nothing is decided until the reaction time has passed
    assert cpu.wait > 0.3 and cpu.timer <= 0
    t = 0.0
    while cpu.wait > 0:
        cpu.update(0.016, Ball, 1100, 360, 56, 130, 650, 380, True)
        t += 0.016
    assert t >= 0.35
    app.back_to_hub()


def test_long_rallies_shrink_paddles_and_speed_up_past_the_cap(app):
    game = _scene(app, "Vs CPU Hard")
    game.state = "play"
    game.ball.vx, game.ball.vy = 800.0, 0.0
    game.rally = 4
    assert game.pressure() == 0
    for _ in range(60):
        game.rally += 1
        game._paddle_hit(0)
        game.ball.vx = -abs(game.ball.vx)
        game.paddle_y[0] = game.ball.y      # keep the ball in reach for the test
        game.update(0.05)
    assert game.ph < pd.PADDLE_H * 0.6
    assert pd.BALL_MAX < game.ball.speed <= pd.BALL_HARD_MAX + 1
    # a fresh point restores full-size paddles
    game.rally = 0
    game.state = "serve"
    for _ in range(60):
        game.update(0.05)
        game.state = "serve"
    assert game.ph > pd.PADDLE_H * 0.95
    app.back_to_hub()


def test_swiping_the_paddle_curves_the_ball(app):
    game = _scene(app, "2 Players")
    game.state = "play"

    def flight(paddle_vy):
        game.ball.x, game.ball.y = 300.0, 360.0
        game.ball.vx, game.ball.vy = 700.0, 0.0
        game.paddle_y[0] = 360.0
        game.paddle_vy[0] = paddle_vy
        game._paddle_hit(0)
        game.ball.vy = 0.0
        game.ball.vx = abs(game.ball.vx)
        y0 = game.ball.y
        for _ in range(30):
            game._curve(1 / 60)
            game.ball.x += game.ball.vx / 60
            game.ball.y += game.ball.vy / 60
        return game.ball.y - y0, game.ball.speed

    still, _ = flight(0.0)
    down, speed_down = flight(pd.PLAYER_SPEED)
    up, _ = flight(-pd.PLAYER_SPEED)
    assert abs(still) < 1e-6
    assert down > 15 and up < -15            # a real bend, and in the swipe's direction
    assert math.isclose(speed_down, math.hypot(game.ball.vx, game.ball.vy))
    app.back_to_hub()


def test_dead_time_between_points_is_short(app):
    game = _scene(app, "Vs CPU")
    game.state = "play"
    game.ball.x = pd.FIELD.right + 30
    game._goal(0)
    assert game.state == "goal"
    t = 0.0
    while game.state == "goal":
        game.update(0.05)
        t += 0.05
    assert game.state == "serve" and game.serve_t == pd.SERVE_QUICK
    assert t + pd.SERVE_QUICK < 2.3             # was about 3.5 s
    app.back_to_hub()


def _drive(game, rng, seconds):
    """A strong, error-prone human stand-in: predicts the return and sometimes misjudges it."""
    from arcadium.games.paddle_duel.cpu import predict_y

    state = {"err": 0.0, "toward": False}
    t = 0.0

    def axis():
        b = game.ball
        if game.state != "play":
            return max(-1, min(1, (pd.FIELD.centery - game.paddle_y[0]) / 20))
        toward = b.vx < 0
        if toward and not state["toward"]:
            state["err"] = rng.gauss(0, 14)
        state["toward"] = toward
        tgt = (predict_y(b.x, b.y, b.vx, b.vy, game.paddle_x(0), pd.FIELD.y, pd.FIELD.bottom) + state["err"]
               if toward else pd.FIELD.centery)
        return max(-1, min(1, (tgt - game.paddle_y[0]) / 12))

    game._keyboard_axes = lambda: (axis(), 0.0)
    game.state, game.serve_t = "serve", pd.SERVE_TIME
    longest = 0
    while game.state != "done" and t < seconds:
        game.update(1 / 60)
        t += 1 / 60
        longest = max(longest, game.rally)
    return t, longest


def test_hard_cpu_match_against_a_strong_player_finishes(app):
    game = _scene(app, "Vs CPU Hard")
    game.dice.seed(11)                           # (a new match draws its own cards otherwise)
    t, longest = _drive(game, random.Random(5), 420)
    assert game.state == "done" and t < 420      # used to stall for 300-400 s
    assert longest < 90                          # used to reach 57-152 hits
    app.back_to_hub()
