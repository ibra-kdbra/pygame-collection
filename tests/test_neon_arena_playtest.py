"""What the measurements of Neon Arena changed: ships that cost more each time, saved smart bombs, an even rate of fire on every
computer, and a new ship that nobody can be on top of."""

import argparse
import importlib.util
import math
import random
from pathlib import Path

import pytest

from arcadium.games.neon_arena import INFO
from arcadium.games.neon_arena import game as ng

TOOL = Path(__file__).resolve().parents[1] / "tools" / "neon_arena_playtest.py"


@pytest.fixture
def bare(app):
    """A run with nobody in it, and nobody coming."""
    def start(mode="Survival"):
        app.storage.game("neon_arena")["seen_help"] = True
        app.launch(INFO, mode)
        g = app.current_game
        g.started, g.invuln, g.dir_t, g.queue = True, 0.0, 1e9, []
        g.keys = [0.0, 0.0, None, False, False]
        g._read_input = lambda: tuple(g.keys)
        return g
    return start


def _enemy(g, kind, x, y, born=1.0):
    e = ng.Enemy(kind, x, y)
    g._init_enemy(e)
    e.born = born
    g.enemies.append(e)
    return e


# ---------------------------------------------------------------- what the score brings
def test_every_ship_takes_twice_the_points_of_the_last():
    ships = [ng.gift_at(3 * i) for i in range(6)]
    assert ships == [0, 75_000, 225_000, 525_000, 1_125_000, 2_325_000]
    ways = [b - a for a, b in zip(ships, ships[1:], strict=False)]
    assert all(b == 2 * a for a, b in zip(ways, ways[1:], strict=False))
    for i in range(5):
        third = ways[i] / 3
        assert [ng.gift_at(3 * i + n) for n in (1, 2)] == [ships[i] + third, ships[i] + 2 * third], "the bombs are a third of the way apart"


def test_the_score_brings_what_it_has_passed(bare):
    g = bare()
    g.lives, g.bombs = 1, 0
    told = []
    g._tell = lambda kind, **kw: told.append((kind, kw.get("what")))
    g._add_score(24_999, 640, 390)
    assert g.gifts == 0 and g.bombs == 0 and g.toward == pytest.approx(1.0, abs=1e-3)
    g._add_score(1, 640, 390)
    assert (g.gifts, g.bombs, g.lives) == (1, 1, 1) and g.toward == pytest.approx(1.0)
    g._add_score(50_000, 640, 390)
    assert (g.gifts, g.bombs, g.lives) == (3, 3, 2) and g.toward == 0.0 and g.next_ship == 225_000
    g._add_score(150_000, 640, 390)
    assert (g.gifts, g.bombs, g.lives) == (6, 5, 3) and g.next_ship == 525_000
    assert [w for k, w in told if k == "bonus"] == ["bomb", "bomb", "bomb", "ship"] * 1 + ["bomb", "bomb", "bomb", "ship"]
    g._add_score(10 ** 9, 640, 390)
    assert g.bombs == 5 and g.lives == 6 and g.score < g.next_ship


def test_what_a_wave_brings_counts_as_well(bare):
    g = bare("Waves")
    g.wave, g.wave_state = 4, "active"
    g.score, g.bombs = ng.BOMB_EVERY - 900, 1
    g._update_wave_state(0.016)
    assert g.wave_state == "break" and g.score == ng.BOMB_EVERY + 100 and g.bombs == 2 and g.gifts == 1


# ---------------------------------------------------------------- a new ship
@pytest.mark.parametrize("had, has", [(0, 2), (1, 2), (2, 2), (4, 4), (5, 5)])
def test_saved_bombs_are_not_lost_with_the_ship(bare, had, has):
    g = bare()
    g.bombs = had
    g._kill_player("c")
    for _ in range(300):
        g.update(0.016)
        if g.alive:
            break
    assert g.alive and g.bombs == has


def test_nobody_can_be_on_top_of_a_new_ship(bare):
    g = bare()
    g._respawn()
    e = _enemy(g, "c", g.px, g.py)
    t = 0.0
    while g.alive and t < 9.0:
        e.x, e.y = g.px, g.py                       # it stays there, whatever the ship does
        e.vx = e.vy = 0.0
        g.update(0.016)
        t += 0.016
        if g.alive:
            assert g.shield > 0.0, "the picture says so for as long as it lasts"
    assert ng.SAFE + ng.COVER - 0.05 < t < ng.SAFE + ng.COVER + 0.05, "but not for ever"


def test_who_gets_there_later_is_not_waited_for(bare):
    g = bare()
    g._respawn()
    for _ in range(int(ng.SAFE / 0.016) + 5):
        g.update(0.016)
    assert g.alive and g.invuln == 0.0 and g.cover == 0.0 and g.shield == 0.0
    _enemy(g, "c", g.px, g.py)
    g.update(0.016)
    assert not g.alive


def _sent(g, seed, seconds, bombs=(), dt=0.016, wells=0):
    """The groups that are sent out in so many seconds: when, and what they are."""
    g.dice, g.play_t, g.dir_t, g.rested, g.queue = random.Random(seed), 0.0, 1.0, 0.0, []
    got, bombs, send = [], list(bombs), g.__class__._send
    g._send = lambda delay, kind, count, pattern, gap, dice: (got.append((g.play_t, kind, count, pattern)), send(g, delay, kind, count, pattern, gap, dice))
    while g.play_t < seconds:
        if bombs and g.play_t >= bombs[0]:
            bombs.pop(0)
            g.bombs = 2
            g._bomb()
        g.invuln = 1.0
        g.enemies, g.spawns, g.queue = [], [], []
        for _ in range(wells):
            _enemy(g, "h", 100, 200)
        g._freeze = 0.0
        g.update(dt)
    return got


def test_a_smart_bomb_gives_time_to_breathe(bare):
    """In Survival nobody else is sent out for a moment."""
    calm, bomb = (_sent(bare(), 11, 20.0, at) for at in ((), (0.5,)))
    assert calm[0][0] == pytest.approx(1.0, abs=0.03) and bomb[0][0] == pytest.approx(0.5 + ng.BREATH, abs=0.05)
    assert bomb[1][0] - bomb[0][0] == pytest.approx(calm[1][0] - calm[0][0], abs=0.03), "and then it goes on as before"


def test_a_day_sends_the_same_groups_to_everybody(bare):
    """However many smart bombs somebody sets off, how fast the computer is, and whether a well is still there."""
    g = bare()
    for seed in range(10):
        plain = [k[1:] for k in _sent(g, seed, 200.0, dt=0.05)]
        assert len(plain) > 40 and len({k[0] for k in plain}) >= 4
        for bombs, dt in (((24.0, 25.0, 64.0, 111.0, 112.5), 0.05), ((90.0,), 1 / 30), *([((), 0.016), ((), 1 / 144)] if seed < 2 else [])):
            other = [k[1:] for k in _sent(g, seed, 200.0, bombs, dt)]
            same = min(len(plain), len(other))
            assert same > 35 and plain[:same] == other[:same], (seed, bombs, dt)
        many = [k[1:] for k in _sent(g, seed, 200.0, dt=0.05, wells=9)]
        same = min(len(plain), len(many))
        assert [a for a in plain[:same] if a[0] != "h"] == [b for a, b in zip(plain, many, strict=False) if a[0] != "h"], "only the wells are left out"


def test_nothing_counts_after_the_last_ship(bare):
    g = bare()
    g.lives, g.score = 1, ng.gift_at(3) - 60
    g.delayed = [[0.1, 300.0, 300.0, (255, 255, 255), 8.0]]
    e = _enemy(g, "s", 300, 300)
    g._kill_player("c")
    assert g.over and g.score == ng.gift_at(3) - 60 + ng.LINK == g._results["score"], "what was going off already did"
    g._kill_enemy(e)
    for _ in range(30):
        g.update(0.016)
    assert g.score == g._results["score"] and g.lives == 0 and g.kills == 0 and not g.delayed and g.downed["s"] == 0


def test_the_net_bends_as_far_on_every_computer(bare):
    g = bare()
    _enemy(g, "h", 300, 300)
    told = []
    g.grid.well = lambda *a: told.append(a)
    for dt in (0.007, 0.016, 0.033, 0.05):
        told.clear()
        g.invuln = 9.0
        g.update(dt)
        assert len(told) == 2, dt


# ---------------------------------------------------------------- every computer
@pytest.mark.parametrize("fps", [20, 24, 30, 45, 60, 75, 90, 120, 144, 240])
def test_the_rate_of_fire_does_not_depend_on_the_computer(bare, fps):
    g = bare()
    g.keys = [0.0, 0.0, (1.0, 0.0), True, False]
    shots, shoot = [0], g._shoot
    g._shoot = lambda: (shots.__setitem__(0, shots[0] + 1), shoot())
    clock, left = 0.0, 0.0
    while clock < 10.0:
        t = 1000.0 / fps + left
        left = t - int(t)
        g.update(int(t) / 1000.0)
        clock += int(t) / 1000.0
    assert abs(shots[0] - 10.0 / ng.FIRE_CD) <= 1, fps


def test_a_rest_does_not_save_up_shots(bare):
    g = bare()
    for _ in range(200):
        g.update(0.016)
    g.keys = [0.0, 0.0, (1.0, 0.0), True, False]
    n = 0
    for _ in range(12):                             # 0.19 s: one at once and one more
        before = len(g.bullets)
        g.update(0.016)
        n += (len(g.bullets) - before) // 2
    assert n == 2


@pytest.mark.parametrize("fps", [20, 30, 60])
def test_no_shot_jumps_over_what_it_hits(bare, fps):
    """The smallest there is, hit in the middle, from every distance."""
    g = bare()
    for i in range(40):
        g.enemies, g.bullets, g.spawns = [], [], []
        g.px, g.py = 100.0, 300.0
        e = _enemy(g, "c", 400.0 + i * 1.3, 500.0)
        e.vx = e.vy = 0.0
        g._update_enemies = lambda _dt: None
        g.bullets.append([200.0, 500.0, 1000.0, 0.0, 1.0])
        for _ in range(fps // 2):
            g.update(1 / fps)
        assert e.dead or e not in g.enemies, i


# ---------------------------------------------------------------- the measurements themselves
def _tool():
    spec = importlib.util.spec_from_file_location("neon_arena_playtest", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_made_up_players_play_the_same_run_twice():
    tool = _tool()
    a, b = (tool.play(("novice", "Survival", 3, {"longest": 60.0})) for _ in range(2))
    assert a == b and a["time"] > 5.0 and a["kills"] > 3 and math.isfinite(a["score"])


def test_the_report_has_a_table_for_every_part(monkeypatch):
    tool = _tool()
    real = tool.play(("novice", "Survival", 3, {"longest": 40.0}))
    asked = []

    class Pool:
        def __init__(self, _jobs): ...
        def __enter__(self): return self
        def __exit__(self, *_a): ...
        def map(self, _play, jobs):
            asked.extend(jobs)
            return [dict(real, kind=k, mode=m, seed=s, more=o, time=real["time"] + s) for k, m, s, o in jobs]

    monkeypatch.setattr(tool, "ProcessPoolExecutor", Pool)
    args = argparse.Namespace(runs=5, jobs=1, longest=900.0, only=None)
    text = tool.report(tool.measure(args), args)
    assert len({tool._key(j) for j in asked}) == len(asked), "nothing is played twice"
    heads = [h[3:] for h in text.splitlines() if h.startswith("## ")]
    assert heads == ["Survival", "Waves", "What takes ships", "Trophies", "From a novice (0) to an expert (1), and beyond", "Smart bombs", "A new ship",
                     "Aiming with the arrow keys", "Slower and faster computers", "Daily challenges"]
    rows = [r for r in text.splitlines() if r.startswith("|")]
    for a, b in zip(rows, rows[1:], strict=False):
        assert a.count("|") == b.count("|") or "---" not in b, "every row has a cell for every column"
    args.only = "keys"
    assert set(tool.measure(args)) == {"keys"}
