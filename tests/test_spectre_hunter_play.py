"""How Spectre Hunter plays, on its rules alone: what the hunter can climb, jump and reach, what hurts, how Endless gets
harder and is scored, and that a daily challenge is the same for everyone who plays it."""

import datetime
import math
import random
import re

import pytest

from arcadium.games.base import by_id
from arcadium.games.spectre_hunter import actors as A
from arcadium.games.spectre_hunter import game as sh
from arcadium.games.spectre_hunter import levels as L

T, DT = L.TILE, 1 / 60


def _stage(app, stage: int = 0, mode: str = "Story"):
    """A game under way, on its own rules, with nobody about."""
    app.launch(by_id("spectre_hunter"), mode)
    g = app.current_game
    if mode == "Story":
        g.begin_stage(stage)
    g.started = True
    g.enemies = [e for e in g.enemies if e.kind == "boss"]
    return g


def _hold(g, frames: int = 1, press: bool = False, **asked) -> None:
    """Play on with these controls held (``press``: jump goes down on the first of the frames)."""
    for k in range(frames):
        c = A.Controls()
        for name, value in asked.items():
            setattr(c, name, value)
        c.jump_pressed = press and k == 0
        g._controls = lambda c=c: c
        g._play(DT)


def _ladder(m, tall: int = 4):
    """A ladder of the map at least so many cells tall, as (column, top row, last row)."""
    for c in range(m.cols):
        rows = [r for r in range(m.rows) if m.get(c, r) in (L.T_LADDER, L.T_LADDER_TOP)]
        if len(rows) >= tall and rows[-1] - rows[0] == len(rows) - 1:
            return c, rows[0], rows[-1]
    raise AssertionError("no such ladder")


# ---------------------------------------------------------------- ladders
def test_only_the_head_of_a_ladder_can_be_stood_on(app):
    maps = [L.build_stage(i) for i in range(len(L.STAGES))]
    g = _stage(app, mode="Endless")
    g._place(L.CHUNKS[10][0], 40)                                         # the ladder tower
    for m in (*maps, g.m):
        rungs = 0
        for c in range(m.cols):
            for r in range(m.rows):
                if m.get(c, r) == L.T_LADDER_TOP:
                    assert m.get(c, r - 1) not in (L.T_LADDER, L.T_LADDER_TOP), (c, r)
                elif m.get(c, r) == L.T_LADDER:
                    assert m.get(c, r - 1) in (L.T_LADDER, L.T_LADDER_TOP), (c, r)
                    rungs += 1
        assert rungs or m not in maps[2:]


def test_a_ladder_is_climbed_left_and_jumped_off(app):
    g = _stage(app, 2)
    p = g.player
    c, top, low = _ladder(g.m, 6)
    foot = (low + 1) * T
    p.teleport(c * T + T / 2, foot)
    _hold(g, 2)
    assert not p.on_ladder
    _hold(g, 1, press=True, up=True, jump_held=True)                      # Up, which is also a jump, takes hold of it
    assert p.on_ladder
    _hold(g, 40, up=True, jump_held=True)
    assert p.on_ladder and p.feet == pytest.approx(foot - 41 * A.CLIMB * DT, abs=8)
    at = p.feet
    _hold(g, 30)
    assert p.on_ladder and p.feet == at                                   # holding on, not standing on a rung
    _hold(g, 1, press=True, up=True, jump_held=True)
    assert p.on_ladder                                                    # Up again climbs on
    _hold(g, 1, press=True, up=True, jump_held=True, move=1.0)
    assert not p.on_ladder and p.b.vy < 0 < p.b.vx                        # with a way to go, it jumps off
    _hold(g, 6, up=True, jump_held=True, move=1.0)
    assert not p.on_ladder                                                # and does not catch hold again at once
    p.teleport(c * T + T / 2, foot)
    _hold(g, 30, up=True)
    _hold(g, 1, press=True, up=True, hop=True, jump_held=True)            # so does the jump key by itself
    assert not p.on_ladder and p.b.vy < 0
    p.teleport(c * T + T / 2, foot)
    _hold(g, 400, up=True)
    assert p.b.on_ground and p.feet == top * T                            # and it leads up onto its head


def test_a_jump_with_up_carries_a_runner_past_a_ladder(app):
    g = _stage(app, 2)
    p = g.player
    c, _top, low = _ladder(g.m, 6)
    p.teleport(c * T + T / 2 - 18, (low + 1) * T)
    p.b.vx = A.RUN
    _hold(g, 1, move=1.0)
    assert p.b.on_ground
    _hold(g, 1, press=True, up=True, jump_held=True, move=1.0)
    _hold(g, 12, up=True, jump_held=True, move=1.0)
    assert not p.on_ladder and p.cx > (c + 1) * T and p.feet < low * T


# ---------------------------------------------------------------- the ground
def test_no_row_of_spikes_is_too_wide_to_jump():
    """Three wide leaves a fifth of a second to jump at a run; four left a fifteenth."""
    for art in [L.stage_art(i) for i in range(len(L.STAGES))] + [c[0] for c in L.CHUNKS]:
        for row in art:
            assert max((len(s) for s in re.findall(r"\^+", row)), default=0) <= 3


def test_everything_worth_having_can_be_reached():
    """On the two stages with most balconies, by the playtest tool's search through every move the hunter can make."""
    import importlib.util
    import sys
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("spectre_hunter_playtest",
                                                  Path(__file__).parents[1] / "tools" / "spectre_hunter_playtest.py")
    tool = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    for key in (("stage", 2), ("stage", 5), ("chunk", 10)):
        found = tool.places(key)
        assert found["stuck"] == 0 and found["missed"] == [] and math.isfinite(found["out"]), key
        # a platform that carries on past a wall may keep a corner nobody can stand on
        assert all(last - first < 3 for _row, first, last in found["shelves"]), (key, found["shelves"])


# ---------------------------------------------------------------- what hurts
def test_a_boss_that_reels_out_of_its_dash_hurts_nobody(app):
    """Shot into its next phase, or beaten, as it rushes: it rises smoothly, and is no danger while it can't be hurt."""
    for left, dying in ((0.67, False), (0.01, True)):
        g = _stage(app, 2)
        g.player.teleport(g.boss.cx0 + 1, g.boss.arena[2])
        g._seal_arena()
        b, p = g.boss, g.player
        b._begin(g, "dash")
        p.inv = 9.0
        while not (b.state == "dashing" and abs(b.x - p.cx) < 200):
            g._hitstop = 0.0
            _hold(g, 1)
        b.hp = b.max_hp * left
        p.hp, p.inv, g._hitstop = 5, 0.0, 0.0
        assert b.lean == 1 and b.deadly and b.hurt(g, 3, 1)
        assert bool(b.dying) == dying
        leans = [b.lean]
        for _ in range(60):
            p.teleport(b.x, b.arena[2])
            g._hitstop, g.eshots = 0.0, []
            _hold(g, 1)
            leans.append(b.lean)
        assert p.hp == 5
        assert leans[0] > 0.9 and leans[-1] == 0 and max(a - c for a, c in zip(leans, leans[1:], strict=False)) < 0.06
        assert b.y < b.arena[2] - 100                                       # and it is not left half in the floor


def test_there_is_always_room_between_two_pillars_of_light(app):
    g = _stage(app, 5)
    g.player.teleport(g.boss.cx0 + 1, g.boss.arena[2])
    g._seal_arena()
    b = g.boss
    for b.phase in (0, 1, 2):
        for _ in range(40):
            b.strikes = []
            b._begin(g, "rain")
            xs = sorted(s[0] for s in b.strikes)
            room = min(q - p for p, q in zip(xs, xs[1:], strict=False)) - 44
            assert room >= g.player.hurt_rect().w + 12


def _dash(g, jump_at: int | None, frames: int = 150) -> int:
    """Hearts lost to a boss's dash by a hunter in the middle of the arena, who jumps on one frame of it (or never)."""
    b, p = g.boss, g.player
    p.teleport(b.cx0 + 1, b.arena[2])
    p.hp, p.inv, p.dead = 5, 0.0, False
    b.phase, b.x, b.y, b.inv, b.fade, b.strikes = 1, b.cx0, b.home_y, 0.0, 1.0, []
    b.hp = b.max_hp * 0.5
    b._begin(g, "dash")
    headings = set()
    for k in range(frames):
        g._hitstop, g.eshots = 0.0, []
        _hold(g, 1, press=k == jump_at, jump_held=jump_at is not None and k >= jump_at)
        if b.state == "dashing":
            headings.add(b.face)
    assert len(headings) == 1                                             # it does not turn as it passes you
    return 5 - p.hp


@pytest.mark.parametrize("stage", [2, 5])
def test_a_boss_dash_can_be_jumped(app, stage):
    g = _stage(app, stage)
    for row in g.m.grid:                                                  # no balcony to land on
        row[:] = bytearray(0 if v == L.T_PLATFORM else v for v in row)
    g.player.teleport(g.boss.cx0 + 1, g.boss.arena[2])
    g._seal_arena()
    assert _dash(g, None) == 1
    clear = [k for k in range(70, 110, 3) if _dash(g, k) == 0]
    assert len(clear) >= 5 and clear[-1] - clear[0] == 3 * (len(clear) - 1)     # a quarter of a second, in one piece


def test_a_boss_flies_low_in_its_dash_and_drifts_slowly_between_attacks(app):
    g = _stage(app, 2)
    g.player.teleport(g.boss.cx0 + 1, g.boss.arena[2])
    g._seal_arena()
    b = g.boss
    floor = b.arena[2]
    b.x, b.y, b.face, b.state, b.st = b.cx0, floor - b.LOW, 1, "dashing", 0.0
    low = b.touch_rect()
    assert b.lean == 1 and floor - 100 < low.top and low.bottom < floor and low.w > low.h
    assert low.right - b.x > b.x - low.left                               # it reaches forward, its robe trails
    b.state = "idle"
    assert b.lean == 0 and b.touch_rect().h == 120 and b.shot_rect().top < b.touch_rect().top - 40
    b.x, b.cd = b.arena[1] - 60, 99.0
    for _ in range(120):
        x = b.x
        b.update(g, DT)
        assert abs(b.x - x) <= b.DRIFT * DT + 1e-6


def test_no_level_of_an_arena_is_safe_from_the_dash_or_without_a_way_out(app):
    """It comes along whatever the hunter stands on: the floor, or a balcony, which can be jumped from or dropped off."""
    for stage in (2, 5):
        g = _stage(app, stage)
        g.player.teleport(g.boss.cx0 + 1, g.boss.arena[2])
        g._seal_arena()
        b, p = g.boss, g.player
        floor = b.arena[2]
        c, r = next((c, r) for r in range(g.m.rows) for c in range(int(b.arena[0] // T) + 3, int(b.arena[1] // T) - 3)
                    if g.m.get(c, r) == L.T_PLATFORM and g.m.get(c + 2, r) == L.T_PLATFORM)
        assert floor - r * T <= 3 * T                                     # a jump away
        x, shelf = (c + 1) * T + T / 2, r * T
        for feet, lane in ((shelf, shelf), (shelf - 70, shelf), (floor, floor)):      # on it, over it, under it
            p.teleport(x, feet)
            assert b._under(g, p) == lane
        edge = next(k for k in range(c, 0, -1) if g.m.get(k - 1, r) != L.T_PLATFORM) * T
        for at, lane in ((edge - p.W / 2 + 1, shelf), (edge - p.W / 2 - 1, floor)):    # a heel on its edge, then past it
            p.teleport(at, shelf)
            assert b._under(g, p) == lane
        lost = {}
        for how in ("stays", "drops"):
            p.teleport(x, shelf)
            p.hp, p.inv = 5, 0.0
            b.phase, b.hp, b.x, b.y, b.strikes = 0, b.max_hp, b.cx0, b.home_y, []
            b._begin(g, "dash")
            for _ in range(190):
                g._hitstop, g.eshots = 0.0, []
                _hold(g, 1, down=how == "drops" and b.state == "dashing")
            assert b.lane == shelf
            lost[how] = 5 - p.hp
        assert lost == {"stays": 1, "drops": 0}


def test_the_hunter_is_hurt_where_it_is_drawn(app):
    g = _stage(app, 0)
    p = g.player
    body, hurt = p.rect(), p.hurt_rect()
    assert hurt.bottom == body.bottom and hurt.x == body.x and hurt.w == body.w and hurt.h == p.TALL > body.h
    hits = {}
    for name, dy in (("shoulder", 48), ("hat", 62)):
        p.inv, p.hp, g.eshots = 0.0, 5, []
        w = A.Wisp(g, p.cx, p.feet - dy - 11)
        w.active, w.update = True, lambda *_: None
        g.enemies = [w]
        g._update_actors(1e-4)
        hits[name] = 5 - p.hp
    assert hits == {"shoulder": 1, "hat": 0}


def test_a_charging_shade_hurts_where_it_leans(app):
    g = _stage(app, 0)
    s = A.Shade(g, 2000, g.player.feet)
    s.dir = 1
    s.state = "patrol"
    stood = s.touch_rect()
    assert stood == s.rect().inflate(-8, -8)
    s.state = "charge"
    right = s.touch_rect()
    s.dir = -1
    left = s.touch_rect()
    assert right.right > stood.right + 10 and left.left < stood.left - 10 and right.top > stood.top
    assert abs((right.centerx + left.centerx) / 2 - s.cx) <= 1 and right.size == left.size


# ---------------------------------------------------------------- Endless
def test_endless_gets_harder_over_minutes_not_seconds():
    at = [L.endless_diff(d) for d in range(0, 5000, 20)]
    assert at[0] == 1.0 and at[-1] == L.ENDLESS_MOST and at == sorted(at)
    assert max(b - a for a, b in zip(at, at[1:], strict=False)) < 0.2              # with no jump anywhere
    assert L.endless_diff(300) < 2.5 and L.endless_diff(600) < 3.5 and L.endless_diff(L.ENDLESS_FULL) == 5.0
    assert L.ENDLESS_FULL * T / A.RUN > 150                               # seconds at a dead run
    assert L.heart_chance(300) == 1.0 and 0.25 < L.heart_chance(5000) < L.heart_chance(1000) < 1.0
    assert [L.rest_every(d) for d in (0, 399, 400, 1200, 9000)] == [6, 6, 7, 9, 12]
    # harder ground joins in one kind at a time
    seen = {}
    for d in (0, 100, 200, 400, 600):
        rng = random.Random(d)
        seen[d] = max(L.CHUNKS[L.endless_chunk(rng, -1, d)[1]][1] for _ in range(200))
    assert list(seen.values()) == [1, 2, 3, 4, 5]


def test_lanterns_in_endless_stand_further_apart_and_give_less_far_out(app):
    g = _stage(app, mode="Endless")
    p = g.player
    for past, heal in ((0, 2), (L.ENDLESS_FULL, 1)):
        g.start_x = g.max_x - past * T
        p.hp = 1
        g.lanterns = [{"x": p.cx, "y": p.feet, "lit": False, "t": 0.0, "k": 0.0}]
        g._pickups(DT)
        assert p.hp == 1 + heal
    g.start_endless()
    rests, spawn = [], g._spawn

    def _spawn(kind, c, r, *more):
        spawn(kind, c, r, *more)
        if kind == "lantern":
            rests.append(c + g.shifted)

    g._spawn = _spawn
    while g.gen_col + g.shifted < 6000:
        g.player.b.x = (g.gen_col - 20) * T
        g._extend()
    gaps = [b - a for a, b in zip(rests, rests[1:], strict=False)]
    assert max(gaps[:2]) < 270 < min(gaps[-3:])                            # (about 160 to 225 at first, 330 and more far out)


def test_a_fall_in_endless_never_puts_the_hunter_back_over_a_pit(app):
    """The view only goes forward. With the last safe ground out of it, its edge used to push the hunter into the pit it
    had come to stand over, again and again, until every heart was gone."""
    for hurt in ("fall", "spikes"):
        g = _stage(app, mode="Endless")
        p, m = g.player, g.m
        for c in range(0, 60):
            for r in range(m.rows):
                m.grid[r][c] = L.T_STONE if r >= 14 and not 18 <= c < 24 and not 40 <= c < 44 else 0
        m.grid[13][34] = L.T_SPIKE
        g.enemies, g.eshots = [], []
        p.teleport(10 * T, 14 * T)                                           # the last safe place, well behind
        safe = p.safe
        p.teleport(*((41.5 * T, 14 * T + 30) if hurt == "fall" else (34.5 * T, 14 * T)))
        p.safe = safe
        g.cam.x = g.max_cam_x = 20 * T                                       # the edge of the view, over the first pit
        g.cam.follow = lambda *a, **k: None
        for _ in range(180):
            g._hitstop = 0.0
            _hold(g, 1)
        assert g.ended_by == hurt and p.hp == 4 and p.b.on_ground            # one heart, not five
        assert p.cx == 24.5 * T and p.feet == 14 * T                         # the first ground still in view


def test_a_spectre_banished_in_endless_scores(app):
    g = _stage(app, mode="Endless")
    for k in range(3):
        g.on_kill(A.Wisp(g, g.player.cx + 100, g.player.feet - 100))
        assert g.floaters.items[-1][2] == f"+{sh.ENDLESS_KILL}"
        assert g.kills == k + 1
    g.motes_got = 7
    g.max_x = g.start_x + 40 * T
    _hold(g)
    assert g.score == 40 + 7 + 3 * sh.ENDLESS_KILL
    shown = g.score
    g._finish_endless()
    assert g.score == shown == g._results["score"]


def _met(app, day, wait: float, fps: int, pace: float) -> list:
    """Every spectre of a daily's course as it is placed, for a player who waits first and runs at ``pace`` px/s."""
    app.launch(by_id("spectre_hunter"), "Endless", daily=day)
    g = app.current_game
    met = []
    spawn = g._spawn

    def _spawn(kind, c, r, *more):
        n = len(g.enemies)
        spawn(kind, c, r, *more)
        if len(g.enemies) > n:
            e = g.enemies[-1]
            met.append((kind, c + g.shifted, r, e.hp, e.t, e.rng.random(), getattr(e, "dir", 0), getattr(e, "cd", 0),
                        getattr(e, "amp", 0), getattr(e, "rate", 0), getattr(e, "speed", 0)))

    g._spawn = _spawn
    g.started = True
    dt, t = 1 / fps, 0.0
    while g.gen_col + g.shifted < 900:
        t += dt
        if t > wait:
            g.player.b.x += pace * dt
            g.player.hp = 5
        g._controls = A.Controls
        g._play(dt)
        random.random()                                                   # whatever else rolls the dice meanwhile
        g.player.teleport(g.player.cx, 13 * T)
    return met


def test_a_daily_has_the_same_spectres_for_everyone(app):
    from arcadium.core.progress import DailyChallenge

    day = DailyChallenge(datetime.date(2031, 3, 4), "spectre_hunter", "Endless", 7)
    first = _met(app, day, 0.0, 60, 900.0)
    other = _met(app, day, 1.3, 30, 1400.0)
    assert len(first) > 30 and first == other
