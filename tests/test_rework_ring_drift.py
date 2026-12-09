"""Ring Drift rework: wrong shapes cost something, the run keeps changing, the next shape is easy to see."""

import datetime
import random

import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.games.base import by_id
from arcadium.games.ring_drift import game as G

INFO = by_id("ring_drift")


def key(k):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))


def launch(app, mode="Normal", seed=5, start=True):
    app.launch(INFO, mode, daily=DailyChallenge(datetime.date(2026, 1, 1), "ring_drift", mode, seed))
    app.draw = lambda: None            # these tests simulate many seconds; skip rendering
    app.step(2)
    gm = app.current_game
    if start:
        key(pygame.K_SPACE)
        app.step(2)
    return gm


def wrong_dot(gm):
    kind = next(k for k in range(gm.ncol) if k != gm.need)
    return G.Dot(gm.angle, kind, 10.0)


# --------------------------------------------------------------------------- mistakes have stakes
def test_wrong_shape_breaks_the_combo_and_lights_a_hazard_on_the_spot(app):
    gm = launch(app)
    gm.combo = 7
    gm.chain = 3.0
    before = len(gm.sweepers)
    dot = wrong_dot(gm)
    gm._wrong(dot)
    assert gm.combo == 0 and gm.wrong == 1
    arc = gm.sweepers[-1]
    assert len(gm.sweepers) == before + 1 and arc.mistake
    assert abs(G.adiff(arc.ang, dot.ang)) < 1e-6
    assert not arc.armed and arc.tele >= 1.0          # a telegraph first, so the rider can leave


def test_mistake_arcs_are_capped_and_eventually_hurt_a_rider_who_stays(app):
    gm = launch(app)
    for _ in range(8):
        gm._wrong(wrong_dot(gm))
    assert sum(s.mistake for s in gm.sweepers) <= G.MAX_MISTAKE_ARCS
    gm.sweepers = []
    gm._wrong(wrong_dot(gm))
    arc = gm.sweepers[0]
    lives = gm.lives
    gm.omega = 0.0
    gm.dir = 0                          # park the rider on the arc
    for _ in range(int((arc.tele + 0.5) * 60)):
        gm.angle = arc.ang
        app.step(1)
    assert gm.lives < lives


def test_wrong_dot_is_picked_up_by_the_rider(app):
    gm = launch(app)
    gm.dots = [wrong_dot(gm)]
    app.step(1)
    assert gm.wrong == 1 and gm.dots == []


# --------------------------------------------------------------------------- the curve keeps rising
def test_new_elements_arrive_over_time(app):
    gm = launch(app)
    assert gm.ncol == 3
    gm.run_t = gm._fourth_at() - 0.01
    app.step(2)
    assert gm.ncol == 4
    # speed keeps rising well past the old 150 s plateau
    gm.run_t = 150
    s150 = gm._speed()
    gm.run_t = 220
    assert gm._speed() > s150
    # wide and twin sweepers only after their time
    gm.run_t = G.WIDE_AT - 1
    gm.sweepers = []
    random.seed(2)
    for _ in range(40):
        gm._spawn_sweeper()
    assert all(s.width < 1.0 for s in gm.sweepers)
    gm.sweepers = []
    gm.run_t = G.TWIN_AT + 1
    for _ in range(40):
        gm._spawn_sweeper()
    assert any(s.width > 1.2 for s in gm.sweepers) and len(gm.sweepers) > 40


def test_dots_drift_after_the_drift_time(app):
    gm = launch(app)
    gm.run_t = 1.0
    gm.dots = []
    for _ in range(30):
        gm._spawn_dot()
    assert not any(d.drift for d in gm.dots if d.kind != G.STAR)
    gm.run_t = G.DRIFT_AT + 5
    gm.dots = []
    for _ in range(30):
        gm.dots = [d for d in gm.dots]
        gm._spawn_dot()
    assert any(d.drift for d in gm.dots)


def test_the_ring_always_holds_the_wanted_shape_and_the_next_one(app):
    gm = launch(app, "Hard", 9)
    rng = random.Random(1)
    for i in range(60 * 40):
        if i % 20 == 0 and rng.random() < 0.5:
            key(pygame.K_SPACE)
        app.step(1)
        if gm.over:
            break
        if i > 60:
            kinds = {d.kind for d in gm.dots}
            assert gm.need in kinds or G.STAR in kinds or gm.dot_cd > 0
    assert gm.run_t > 5


def test_idle_play_does_not_last(app):
    """Never tapping runs into wrong shapes and arcs: well under half a minute on Normal."""
    gm = launch(app, "Normal", 3)
    for _ in range(60 * 45):
        app.step(1)
        if gm.over:
            break
    assert gm.over and gm.run_t < 35 and gm.wrong >= 3


# --------------------------------------------------------------------------- readability
def test_next_shape_indicator_sits_under_the_score_and_follows_the_cycle(app):
    gm = launch(app, start=False)
    surf = pygame.Surface((1280, 720))
    region = pygame.Rect(440, 88, 400, 64)
    shots = []
    for need in range(3):
        gm.need = need
        gm.need_pop = 0.0
        surf.fill((0, 0, 0))
        gm._draw_need(surf)
        shots.append(pygame.image.tobytes(surf.subsurface(region), "RGB"))
        # nothing is drawn outside the tile area
        outside = surf.copy()
        outside.fill((0, 0, 0), region)
        assert pygame.mask.from_threshold(outside, (0, 0, 0), (1, 1, 1, 255)).count() == 1280 * 720
    assert len(set(shots)) == 3


def test_wanted_dots_are_bigger_and_brighter_than_the_rest(app):
    gm = launch(app, start=False)
    gm.dots = [G.Dot(0.0, gm.need, 10.0), G.Dot(2.0, (gm.need + 1) % 3, 10.0)]
    for d in gm.dots:
        d.age = 1.0
    surf = pygame.Surface((1280, 720))
    gm._draw_dots(surf)

    def lit(angle):
        x, y = G.pos_on_ring(angle)
        box = surf.subsurface(pygame.Rect(int(x) - 30, int(y) - 30, 60, 60))
        return pygame.mask.from_threshold(box, (0, 0, 0), (12, 12, 12, 255)).count()

    assert 3600 - lit(0.0) > 1.5 * (3600 - lit(2.0))


# --------------------------------------------------------------------------- daily
def test_same_seed_gives_the_same_run(app):
    def play():
        gm = launch(app, "Normal", 21)
        rng = random.Random(8)
        for i in range(60 * 15):
            if i % 11 == 0 and rng.random() < 0.6:
                key(pygame.K_SPACE)
            app.step(1)
        return gm.score, gm.wrong, [round(d.ang, 6) for d in gm.dots], round(gm.angle, 6)

    assert play() == play()


@pytest.mark.parametrize("mode", ["Normal", "Hard"])
def test_trophies_are_reachable(app, mode):
    gm = launch(app, mode)
    gm.combo = 17
    gm.score = G.HARD_GOAL - 1 if mode == "Hard" else 0
    gm._collect(G.Dot(gm.angle, gm.need, 10.0))
    assert gm.unlocked("first_match") and gm.unlocked("full_chain")
    assert gm.unlocked("hard_300") == (mode == "Hard")
    gm.ncol = 4
    gm.need = 3
    gm._collect(G.Dot(gm.angle, 3, 10.0))
    assert gm.unlocked("fourth_shape")
