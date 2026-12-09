"""Regression tests for the Neon Highway rework: crash cost, clock pacing, bend warnings, auto-throttle, Endless chain."""

import datetime
import random

import pygame

from arcadium.games.base import by_id
from arcadium.games.neon_highway import game as nh
from arcadium.games.neon_highway.track import SEG, Track


def _scene(app, mode="Arcade"):
    app.launch(by_id("neon_highway"), mode)
    app.step(3)
    g = app.current_game
    g.started = True
    for i, c in enumerate(g.cars):  # park traffic far down the road unless a test places it
        c.z = g.pos + 90000 + i * 20000
        c.speed = nh.MAX_SPEED * 0.3
    return g


def _key(k, down=True):
    kind = pygame.KEYDOWN if down else pygame.KEYUP
    pygame.event.post(pygame.event.Event(kind, key=k, mod=0, unicode="", scancode=0))


# ---------------------------------------------------------------- crashes and the clock
def test_crash_costs_clock_time_in_arcade(app):
    g = _scene(app)
    g.time_left = 20.0
    g._crash(None, "palm")
    assert g.time_left == 20.0 - nh.crash_cost(1) == 17.0
    assert g.hits == 1 and g.invuln > 0
    g.stage = 5
    g._crash(None, "palm")
    assert g.time_left == 17.0 - nh.crash_cost(5)
    assert nh.crash_cost(5) > nh.crash_cost(1) >= 3.0


def test_a_crash_can_run_out_the_clock(app):
    g = _scene(app)
    g.time_left = 2.0
    g._crash(None, "palm")
    assert g.time_left == 0.0
    app.step(12)                    # past the hit-stop
    assert g.state == "timeup"


def test_endless_crash_costs_a_heart_not_time(app):
    g = _scene(app, "Endless")
    t0 = g.time_left
    g.pass_combo, g.combo_t = 4, 2.0
    g._crash(None, "palm")
    assert g.time_left == t0 and g.hits == 1
    assert g.pass_combo == 0, "a crash breaks the chain"


def test_checkpoint_pace_tightens_from_stage_three():
    assert nh.checkpoint_pace(1) > nh.checkpoint_pace(2) >= 1.25
    paces = [nh.checkpoint_pace(s) for s in range(3, 12)]
    assert paces[0] <= 1.2 and paces == sorted(paces, reverse=True)
    assert min(paces) >= 1.04                      # never faster than a perfect run could manage


def test_checkpoint_bonus_matches_pace(app):
    g = _scene(app)
    g.stage = 4
    g.time_left = 10.0
    nxt = g.track.section_len[1]
    g.gate_i = 0
    g._checkpoint()
    full = nxt * SEG / nh.MAX_SPEED
    assert abs((g.time_left - 10.0) - full * nh.checkpoint_pace(4)) < 1e-6


def test_no_checkpoint_bonus_during_the_time_up_pause(app):
    g = _scene(app)
    g.state = "timeup"
    g.time_left = 0.0
    g.pos = g.track.gates[0] * SEG - nh.PLAYER_Z - 50
    g.speed = nh.MAX_SPEED
    g.update(1 / 60)
    assert g.time_left == 0.0


# ---------------------------------------------------------------- bends
def test_safe_speed_is_consistent_with_the_steering_model():
    assert nh.safe_speed(0.0) == 1.0 and nh.safe_speed(2.0) == 1.0
    speeds = [nh.safe_speed(c) for c in (2.5, 3, 4, 5, 6)]
    assert speeds == sorted(speeds, reverse=True) and speeds[2] < 0.75
    for c in (3.0, 4.0, 6.0):
        sp = nh.safe_speed(c)
        authority = nh.STEER_RATE * (0.1 + 0.9 * sp)
        push = 2 * sp * sp * c * nh.CENTRIFUGAL
        assert push <= authority + 1e-9, "at the suggested speed full lock can still hold the bend"
    # and the full-throttle problem the audit found is real: at full speed the hardest bends beat the steering
    assert 2 * 1.0 * 4 * nh.CENTRIFUGAL > nh.STEER_RATE


def test_stage_one_opens_with_a_sharp_bend():
    for seed in range(25):
        t = Track(1, random.Random(seed))
        assert max(abs(c) for c in t.curve[:400]) >= 4, seed


def test_bend_warning_shows_ahead_and_matches_direction(app):
    g = _scene(app)
    track = g.track
    seg = next(i for i, c in enumerate(track.curve) if abs(c) >= 3.9)
    g.pos = (seg - 50) * SEG
    g._scan_bend(seg - 50)
    assert g.bend is not None
    direction, safe = g.bend
    assert direction == (1 if track.curve[seg] > 0 else -1) and 0.4 < safe < 0.8
    g._scan_bend(0)                                # the opening straight has nothing to warn about
    assert g.bend is None


def test_first_bends_get_the_wordy_lift_off_hint(app):
    g = _scene(app)
    g.speed = nh.MAX_SPEED
    g.bend = (1, 0.65)
    g.bends_seen = 1
    drawn = []
    import arcadium.games.neon_highway.game as mod
    orig = mod.draw_vtext
    mod.draw_vtext = lambda surf, text, *a, **k: drawn.append(text)
    try:
        g._draw_bend_warning(app.screen, 0.5)
        g.stage, g.bends_seen = 3, 9
        g._draw_bend_warning(app.screen, 0.5)
        g.speed = nh.MAX_SPEED * 0.5
        g._draw_bend_warning(app.screen, 0.5)
    finally:
        mod.draw_vtext = orig
    assert drawn[0].startswith("Lift off") and drawn[1].startswith("Slow") and drawn[2].startswith("Hold")


# ---------------------------------------------------------------- auto-throttle
def test_auto_throttle_holds_the_pedal_after_the_start(app):
    g = _scene(app)
    g.auto = True
    _, throttle, brake = g._controls()
    assert throttle and not brake
    g.started = False
    assert not g._controls()[1], "auto-throttle waits for the player to start"
    g.started = True
    _key(pygame.K_DOWN)
    app.step(2)
    assert g._controls()[2], "braking still works"


def test_c_toggles_auto_throttle_and_it_is_remembered(app):
    g = _scene(app)
    assert not g.auto
    _key(pygame.K_c)
    app.step(2)
    assert g.auto and g.data["auto"] is True
    assert "on" in g.pause_actions()[0][0]
    app.launch(by_id("neon_highway"), "Arcade")
    assert app.current_game.auto
    app.current_game._toggle_auto()
    assert not app.current_game.auto


# ---------------------------------------------------------------- Endless chain
def test_chain_multiplier_grows_then_caps():
    assert nh.chain_multiplier(0) == 1.0
    assert nh.chain_multiplier(4) == 2.0
    assert nh.chain_multiplier(8) == nh.chain_multiplier(20) == 3.0


def _drive_points(g, seconds, chain):
    g.pass_combo, g.combo_t = chain, 99.0
    g.speed = nh.MAX_SPEED * 0.8
    p0 = g.points
    for _ in range(int(seconds * 60)):
        g.speed = nh.MAX_SPEED * 0.8
        g.combo_t = 99.0
        g.update(1 / 60)
    return g.points - p0


def test_close_pass_chain_multiplies_endless_score(app):
    plain = _drive_points(_scene(app, "Endless"), 3, 0)
    chained = _drive_points(_scene(app, "Endless"), 3, 6)
    assert chained > plain * 2.2


def test_close_pass_in_endless_awards_points_and_extends_chain(app):
    g = _scene(app, "Endless")
    g.speed = nh.MAX_SPEED * 0.8
    car = nh.Car()
    car.x = 0.4
    g.px = 0.0
    before = g.points
    g._on_pass(car)
    g._on_pass(car)
    assert g.pass_combo == 2 and g.points > before + 25
    assert g.best_chain == 2


def test_endless_score_is_points_and_arcade_score_is_distance(app):
    g = _scene(app, "Endless")
    _drive_points(g, 2, 0)
    assert g.score == int(g.points) > 0
    a = _scene(app, "Arcade")
    for _ in range(120):
        a.speed = nh.MAX_SPEED
        a.update(1 / 60)
    assert a.score == a.km > 0
    info = by_id("neon_highway")
    assert info.fmt(12.34, "Arcade") == "12.3 km" and info.fmt(2345, "Endless") == "2,345"


def test_long_haul_trophy_still_uses_real_distance(app):
    g = _scene(app, "Endless")
    g.km = 19.99
    g.km += 0.005
    g.speed = nh.MAX_SPEED
    g.update(0.1)
    assert g.unlocked("long_haul")


# ---------------------------------------------------------------- determinism and budget
def test_tracks_and_traffic_follow_the_daily_seed(app):
    from arcadium.core.progress import DailyChallenge

    day = DailyChallenge(datetime.date(2030, 1, 2), "neon_highway", "Endless", 99)
    snaps = []
    for _ in range(2):
        app.launch(by_id("neon_highway"), "Endless", daily=day)
        g = app.current_game
        g.started = True
        for _ in range(180):
            g.update(1 / 60)
        snaps.append((g.track.curve[:300], [(round(c.z), c.x, c.kind) for c in g.cars], round(g.pos), g.points))
    assert snaps[0] == snaps[1]


def test_frame_stays_in_budget(app):
    import time

    g = _scene(app)
    g.cars = [nh.Car() for _ in range(14)]
    g._place_cars()
    surf = app.screen
    for _ in range(10):
        g.speed = nh.MAX_SPEED * 0.7
        g.update(1 / 60)
        g.draw(surf)
    t0 = time.perf_counter()
    for _ in range(40):
        g.speed = nh.MAX_SPEED * 0.7
        g.update(1 / 60)
        g.draw(surf)
    assert (time.perf_counter() - t0) / 40 < 0.015      # generous: the target is 5 ms on a quiet desktop
