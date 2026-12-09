"""Orbit Dash rework: a fair first dash, no unavoidable deaths, real choices, a daily-safe run."""

import datetime
import math
import random

import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.games.base import by_id
from arcadium.games.orbit_dash import game as G

INFO = by_id("orbit_dash")


def key(k):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))


def launch(app, mode="Normal", seed=5):
    app.launch(INFO, mode, daily=DailyChallenge(datetime.date(2026, 1, 1), "orbit_dash", mode, seed))
    app.draw = lambda: None            # these tests simulate many seconds; skip rendering
    app.step(2)
    return app.current_game


def flight_clear(gm, target, delay=1):
    """Walk a dash forward on the live ring state; False if it would touch an armed hazard."""
    dt = 1 / 60
    phases = [r.phase + r.speed * dt * delay for r in gm.rings]
    dist, out = 0.0, True
    while True:
        phases = [p + r.speed * dt for p, r in zip(phases, gm.rings, strict=True)]
        if out:
            dist += G.DASH_OUT * dt
            if dist >= target.radius:
                dist, out = target.radius, False
        else:
            dist -= G.DASH_BACK * dt
            if dist <= 0:
                return True
        px, py = 640 + math.cos(target.angle) * dist, 360 + math.sin(target.angle) * dist
        for p, r in zip(phases, gm.rings, strict=True):
            for k, off in enumerate(r.offs):
                if r.appear[k] >= 1 and math.hypot(640 + math.cos(p + off) * r.radius - px,
                                                   360 + math.sin(p + off) * r.radius - py) < G.HIT_DIST:
                    return False


def careful_bot(gm, app, seconds):
    """Dash only when the locked target can be reached and left without touching a hazard."""
    for _ in range(int(seconds * 60)):
        t = gm.lock
        ready = gm.state == "home" and gm.settle <= 0 and gm.buffered <= 0
        if ready and t is not None and t.life - t.age > 0.1 and flight_clear(gm, t):
            key(pygame.K_SPACE)
        app.step(1)
        if gm.over:
            break


# --------------------------------------------------------------------------- first dash
def test_rings_run_before_the_first_tap(app):
    gm = launch(app)
    before = [r.phase for r in gm.rings]
    app.step(30)
    assert not gm.started
    assert all(r.phase != b for r, b in zip(gm.rings, before, strict=True) if r.speed)
    assert gm.state == "home" and not gm.over


@pytest.mark.parametrize("mode", ["Normal", "Hard"])
def test_first_dash_can_always_be_made_safely(app, mode):
    """Wherever the hazards start, a gap exists within a few seconds of the aim line locking on."""
    for seed in range(12):
        gm = launch(app, mode, seed)
        found = False
        for _ in range(60 * 8):
            t = gm.lock
            if t is not None and flight_clear(gm, t):
                found = True
                break
            app.step(1)
        assert found, (mode, seed)


# --------------------------------------------------------------------------- fairness at level-up
def test_level_up_keeps_ring_phases_and_arms_new_hazards_late(app):
    gm = launch(app)
    app.step(3)
    gm.collected = G.LEVEL_EVERY - 1
    gm.goal = gm.targets[0]
    gm.arrive()                       # the 4th target
    gm.state = "back"
    phases = [r.phase for r in gm.rings]
    unarmed_before = sum(not armed for r in gm.rings for *_, armed in r.hazards())
    gm.land()
    assert gm.level == 1 and gm.settle > 0
    assert [r.phase for r in gm.rings] == phases        # nothing teleports on the level-up
    assert sum(not armed for r in gm.rings for *_, armed in r.hazards()) > unarmed_before
    # the dash is held back until the new layout has settled
    key(pygame.K_SPACE)
    app.step(3)
    assert gm.state == "home" and gm.taps == 0
    app.step(int(G.SETTLE * 60) + 2)
    key(pygame.K_SPACE)
    app.step(2)
    assert gm.taps == 1


@pytest.mark.parametrize("mode", ["Normal", "Hard"])
def test_careful_play_never_dies_to_a_hazard(app, mode):
    """With the layout visible, every death is a choice: a bot that looks first is never hit."""
    for seed in (0, 1):
        gm = launch(app, mode, seed)
        careful_bot(gm, app, 30)
        assert gm.score > 20
        if gm.over:
            assert gm.misses >= gm.max_misses, "died to a hazard a careful player could see"


# --------------------------------------------------------------------------- decisions
def test_targets_pay_by_lane_and_far_ones_cross_more_rings(app):
    assert [v for _, v in G.LANES] == sorted(v for _, v in G.LANES)
    assert G.LANES[0][0] < G.RING_STEP * 2 < G.LANES[-1][0]
    gm = launch(app)
    key(pygame.K_SPACE)
    app.step(2)
    for lane in range(3):
        t = G.Target(1.0, lane, 20.0)
        gm.targets = [t]
        gm.goal = t
        before = gm.score
        gm.streak = 0
        gm.arrive()
        assert gm.score - before == G.LANES[lane][1]


def test_slots_and_lanes_give_a_real_choice(app):
    gm = launch(app)
    assert len(gm.targets) >= 2
    assert len({t.lane for t in gm.targets}) == len(gm.targets)


def test_thread_bonus_is_banked_only_when_home(app):
    gm = launch(app)
    gm.pending = 2
    before = gm.score
    gm.state = "back"
    gm.land()
    assert gm.score == before + 2 and gm.threads == 2 and gm.pending == 0
    # a death with a bonus waiting loses it
    gm.pending = 3
    score = gm.score
    gm.die((640, 360))
    assert gm.score == score


def test_whiff_and_expiry_cost_something(app):
    gm = launch(app)
    key(pygame.K_SPACE)
    app.step(2)
    gm.streak = 4
    gm.goal = None
    gm.arrive()
    assert gm.streak == 0 and gm.state == "back"
    gm.state = "home"
    for _ in range(60 * 30):
        app.step(1)
        if gm.over:
            break
    assert gm.over and gm.misses >= gm.max_misses       # idling after the start ends the run


def test_lock_survives_a_late_tap(app):
    gm = launch(app)
    gm.started = True
    t = gm.targets[0]
    gm.aim = t.angle
    app.step(1)
    assert gm.lock is t
    gm.aim = t.angle + 1.0               # the line has just moved off
    gm.input.last_device = "keyboard"
    gm._update_lock(1 / 60)
    assert gm.lock is None and gm.lapsed is t
    gm.dash()
    assert gm.goal is t and gm.limit == t.radius


def test_plan_adds_one_new_thing_at_a_time_and_stays_small(app):
    prev = 0
    for lv in range(0, 16):
        counts = [c for c, _, _ in G.plan(lv, False)]
        total = sum(counts)
        assert total - prev <= 1, lv
        assert total <= 10
        prev = max(prev, total)
    assert sum(c for c, _, _ in G.plan(0, False)) == 1       # the very first level has a single hazard


# --------------------------------------------------------------------------- daily
def test_same_seed_gives_the_same_run(app):
    def play():
        gm = launch(app, "Normal", 11)
        rng = random.Random(3)
        for i in range(60 * 12):
            if i % 7 == 0 and rng.random() < 0.7:
                key(pygame.K_SPACE)
            app.step(1)
        return gm.score, gm.taps, [round(r.phase, 6) for r in gm.rings], [(t.lane, round(t.angle, 6)) for t in gm.targets]

    assert play() == play()
