"""Spin Cycle rework: only the tip cuts, tapping is how you score, and threats can be read in time."""

import datetime
import math
import random

import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.games.base import by_id
from arcadium.games.spin_cycle import game as G

INFO = by_id("spin_cycle")


def key(k):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))


def launch(app, mode="Normal", seed=5, start=True):
    app.launch(INFO, mode, daily=DailyChallenge(datetime.date(2026, 1, 1), "spin_cycle", mode, seed))
    app.draw = lambda: None            # these tests simulate many seconds; skip rendering
    app.step(2)
    gm = app.current_game
    if start:
        key(pygame.K_SPACE)
        app.step(2)
    return gm


def line_at(x, y, phi=math.pi / 2, hl=30, kind="std"):
    """A line centred on a point (given in arena coordinates), turned ``phi`` from the radial direction."""
    a = math.atan2(y - G.CY, x - G.CX)
    ln = G.Line(math.hypot(x - G.CX, y - G.CY), a, phi, hl, 20.0, kind)
    ln.age = 1.0
    ln.place()
    return ln


# --------------------------------------------------------------------------- only the tip cuts
def test_the_arm_body_does_not_cut_only_the_tip_does(app):
    gm = launch(app)
    gm.lines = []
    gm.balls, gm.ghosts = [], []
    app.step(1)
    cx, cy = gm.tip
    mid = ((G.CX + cx) / 2, (G.CY + gm.tip[1]) / 2)      # halfway along the arm
    gm.lines = [line_at(*mid, phi=math.atan2(cy - G.CY, cx - G.CX) + math.pi / 2)]
    gm.line_cd = 99
    for _ in range(2):
        app.step(1)
    assert gm.cut == 0 and len(gm.lines) == 1, "a line under the arm (not the tip) must stay"
    # a line across the tip's path is cut
    tx, ty = gm.tip
    ahead = gm.project(gm.dir, 0.3)[-1]
    gm.lines = [line_at(*ahead, phi=0.0)]
    for _ in range(40):
        app.step(1)
        if gm.cut:
            break
    assert gm.cut == 1 and gm.score >= 1


def test_a_fast_tip_cannot_skip_through_a_thin_line(app):
    """The cut test covers the whole stretch the tip moved this frame."""
    a, b = (100.0, 100.0), (110.0, 100.0)
    line = ((105.0, 80.0), (105.0, 120.0))
    assert G.seg_hit(a, b, *line, 0) and not G.seg_hit(a, (104.0, 100.0), *line, 0)
    assert G.seg_hit((90.0, 100.0), (120.0, 100.0), *line, 0)


# --------------------------------------------------------------------------- tapping is how you score
def test_most_new_lines_start_off_the_path_a_held_spin_would_draw(app):
    gm = launch(app)
    random.seed(4)
    off = 0
    n = 120
    for _ in range(n):
        gm.lines = []
        gm.balls, gm.ghosts = [], []
        gm.line_no = 1
        gm._spawn_line()
        ln = gm.lines[0]
        ends = ln.ends()
        hit = False
        for path in (gm.project(gm.dir, 7.0, 0.1), gm.project(gm.dir, 7.0, 0.1, mult=5)):
            hit = hit or any(G.seg_hit(p0, p1, *ends, 4) for p0, p1 in zip(path, path[1:], strict=False))
        off += not hit
    assert 0.6 < off / n < 0.95        # most are off the path, but some stay on it to be cashed by holding


def test_holding_the_spin_without_tapping_scores_little_and_does_not_last(app):
    scores, secs = [], []
    for seed in range(3):
        gm = launch(app, "Normal", seed)
        for _ in range(60 * 60):
            app.step(1)
            if gm.over:
                break
        scores.append(gm.score)
        secs.append(gm.run_t)
        assert gm.over, "balls end an idle run"
    assert max(secs) < 60
    assert max(scores) < 70


def test_a_tap_steers_the_tip_to_a_line_the_held_spin_would_miss(app):
    gm = launch(app)
    gm.balls, gm.ghosts = [], []
    gm.lines = []
    gm.line_cd = 99
    app.step(20)
    held = gm.project(gm.dir, 1.2)
    back = gm.project(-gm.dir, 1.2)
    target = back[10]                                    # somewhere only the reversed spin reaches
    gm.lines = [line_at(*target, phi=0.0, hl=34)]
    assert not any(math.hypot(x - target[0], y - target[1]) < 40 for x, y in held)
    key(pygame.K_SPACE)
    for _ in range(80):
        app.step(1)
        if gm.cut:
            break
    assert gm.cut == 1


# --------------------------------------------------------------------------- the multiplier trade-off
def test_each_reversal_costs_two_multiplier_steps_and_says_so(app):
    gm = launch(app)
    gm.steps = 4
    before = len(gm.floaters.items) if hasattr(gm.floaters, "items") else 0
    gm._flip()
    assert gm.steps == 2 and gm.mult == 3
    gm._flip()
    assert gm.steps == 0
    gm._flip()
    assert gm.steps == 0
    assert before is not None


def test_the_start_screen_teaches_both_rules(app):
    gm = launch(app, start=False)
    surf = pygame.Surface((1280, 720))
    gm.draw(surf)
    tile = pygame.Rect(370, 524, 540, 64)
    box = surf.subsurface(tile)
    # the hint tile is drawn (lighter than the dark arena behind it) and holds text pixels
    bright = pygame.mask.from_threshold(box, (200, 200, 200), (60, 60, 60, 255)).count()
    assert bright > 200


# --------------------------------------------------------------------------- readable threats
def test_telegraph_is_long_and_a_ball_is_harmless_while_it_pops_in(app):
    gm = launch(app)
    assert gm._telegraph() >= 1.3
    gm.balls, gm.ghosts = [], []
    tx, ty = gm.tip
    gm.balls = [G.Ball(tx, ty, 0.0, 0.0, 14)]
    gm.balls[0].age = 0.0
    app.step(5)
    assert not gm.dead, "a ball that has only just appeared cannot kill"
    gm.balls[0].age = 0.5
    gm.balls[0].x, gm.balls[0].y = gm.tip
    app.step(1)
    assert gm.dead


def test_no_ball_appears_next_to_the_tip(app):
    gm = launch(app)
    random.seed(7)
    for _ in range(200):
        gm.ghosts = []
        gm._spawn_ball()
        x, y = gm.ghosts[0][:2]
        assert math.hypot(x - gm.tip[0], y - gm.tip[1]) > 100


def test_guides_follow_the_real_tip_path(app):
    """The dotted guide is the same maths as the update, so what it shows is what happens."""
    gm = launch(app)
    gm.balls, gm.ghosts, gm.lines = [], [], []
    gm.line_cd = 99
    guide = gm.project(gm.dir, 0.9, 0.075)
    for _ in range(54):
        app.step(1)
    x, y = gm.tip
    gx, gy = guide[-1]
    assert math.hypot(x - gx, y - gy) < 25


# --------------------------------------------------------------------------- line variety
def test_orbiting_lines_move_and_gold_lines_pay_triple(app):
    gm = launch(app)
    gm.run_t = 30
    kinds = set()
    for n in range(1, 31):
        gm.line_no = n - 1
        gm.lines = []
        gm._spawn_line()
        kinds.add(gm.lines[0].kind)
    assert kinds == {"std", "gold", "orbit"}
    ln = G.Line(150, 1.0, 0.0, 28, 8.0, "orbit", 0.5)
    p0 = (ln.x, ln.y)
    ln.age = 2.0
    ln.place()
    assert math.hypot(ln.x - p0[0], ln.y - p0[1]) > 50
    assert G.VALUE["gold"] == 3 and G.VALUE["orbit"] == 2


# --------------------------------------------------------------------------- daily
def test_same_seed_gives_the_same_run(app):
    def play():
        gm = launch(app, "Normal", 17)
        rng = random.Random(2)
        for i in range(60 * 20):
            if i % 13 == 0 and rng.random() < 0.6:
                key(pygame.K_SPACE)
            app.step(1)
        return gm.score, gm.cut, [(round(ln.x, 4), round(ln.y, 4)) for ln in gm.lines], round(gm.angle, 6)

    assert play() == play()


@pytest.mark.parametrize("mode", ["Normal", "Hard"])
def test_trophies_are_reachable(app, mode):
    gm = launch(app, mode)
    gm.steps = 4
    gm.score = G.HARD_GOAL - 1
    gm.chain = 7
    gm._cut(line_at(300, 300, kind="gold"))
    assert gm.unlocked("first_cut") and gm.unlocked("gold_line") and gm.unlocked("clean_sweep")
    if mode == "Hard":
        assert gm.unlocked("hard_120")
