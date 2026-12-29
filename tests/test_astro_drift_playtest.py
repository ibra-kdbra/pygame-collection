"""What the measurements of Astro Drift changed: extra ships that cost more in the end, jumps that lead where there is room, waves that
differ, the same game on every computer, and three quiet minutes whose multiplier takes longer than half a minute to climb."""

import argparse
import importlib.util
import math
import random
import statistics
from pathlib import Path

import pytest

from arcadium.config import HEIGHT, WIDTH
from arcadium.games.astro_drift import INFO, sound
from arcadium.games.astro_drift import game as ad

from . import test_astro_drift_3d as kit3d
from .test_astro_drift_3d import IDLE, _open

LUCK = 3                                            # how the dice fall in the games below: the same every time

engine = kit3d.engine                                   # the same small worlds
TOOL = Path(__file__).resolve().parents[1] / "tools" / "astro_drift_playtest.py"


@pytest.fixture
def bare(app):
    """A run in the classic window with one rock, far away, that stands still."""
    def start(mode="Classic"):
        app.storage.game("astro_drift")["seen_help"] = True
        app.launch(INFO, mode)
        g = app.current_game
        g.dice, g.luck = random.Random(LUCK), random.Random(LUCK + 1)
        g.started, g.invuln, g.saucer_t, g.sx, g.sy = True, 0.0, 1e9, 640.0, 360.0
        g.rocks = [_rock(1150.0, 640.0)]
        g.keys = dict(IDLE)
        g._controls = lambda: dict(g.keys)
        return g
    return start


def _rock(x, y, vx=0.0, vy=0.0, size=0):
    return ad.Rock(x, y, vx, vy, size, random.Random(1))


def _crowd(g, wave, rng):
    """A field in the middle of a wave: some of its rocks are broken already, and all of them are anywhere."""
    g._plan_wave(wave)
    rocks = []
    for r in g.coming:
        for _ in range(rng.choice((1, 1, 2, 3))):
            size = min(2, r.size + rng.randint(0, 2))
            fast, way = rng.uniform(*ad.CHILD_SPEED[size]) * ad.pace(wave), rng.uniform(0, math.tau)
            rocks.append(_rock(rng.uniform(0, WIDTH), rng.uniform(0, HEIGHT), math.cos(way) * fast, math.sin(way) * fast, size))
    g.coming, g.coming_wave = [], 0
    return rocks


# ---------------------------------------------------------------- extra ships
def test_ships_cost_twice_as_much_after_the_fifth():
    assert [ad.gift_at(n) for n in range(9)] == [0, 10_000, 20_000, 30_000, 40_000, 50_000, 70_000, 90_000, 110_000]


def test_the_score_brings_ships_and_says_how_far_the_next_one_is(bare):
    g = bare()
    g.lives, g.score = 1, 5_000
    g._gift()
    assert g.lives == 1 and g.toward == 0.5 and g.next_life == 10_000
    for score, ships, after in ((10_000, 2, 20_000), (49_990, 5, 50_000), (50_010, 6, 70_000), (69_990, 6, 70_000), (70_000, 7, 90_000)):
        g.score = score
        for _ in range(4):
            g._gift()
        assert (g.lives, g.next_life) == (ships, after), score
    assert g.toward == 0.0
    g.score = 80_000
    assert g.toward == 0.5


def test_zen_brings_none(bare):
    g = bare("Zen")
    g.score = 500_000
    g._gift()
    assert g.gifts == 0 and g.next_life == 10_000


# ---------------------------------------------------------------- jumps
def test_how_much_room_there_is_takes_in_where_everything_goes(bare):
    """Round the edge as well: what flies away from you may be back from the other side before you know it."""
    g, rng = bare(), random.Random(5)
    for i in range(60):
        g.rocks = _crowd(g, rng.randint(1, 20), rng)[:6]
        x, y = rng.uniform(80, WIDTH - 80), rng.uniform(80, HEIGHT - 80)
        nearest = min(math.hypot(ad.wrap_d(x, r.x + r.vx * t / 100, WIDTH), ad.wrap_d(y, r.y + r.vy * t / 100, HEIGHT)) - r.r - ad.SHIP_R
                      for r in g.rocks for t in range(int(ad.AHEAD * 100) + 1))
        assert g._room(x, y) == pytest.approx(nearest, abs=1.5), i
    g.rocks = [_rock(1200.0, 300.0, 600.0, 0.0, 2)]
    assert g._room(100.0, 300.0) < 0.0 < g._room(1000.0, 300.0)


@pytest.mark.parametrize("wave", [1, 5, 9, 14, 20])
def test_a_ship_that_jumped_well_is_not_hit_at_once(bare, monkeypatch, wave):
    """However many rocks there are, and even if nobody touches the keys."""
    monkeypatch.setattr(ad.AstroDrift, "jump_risk", 0.0)
    g, rng = bare(), random.Random(wave)
    places = set()
    for i in range(12):
        g.rocks, g.alive, g.jump_cd = _crowd(g, wave, rng), True, 0.0
        g.invuln = 9.0
        g._jump()
        for _ in range(int(ad.JUMP_TIME * 60) + 2):
            g.update(1 / 60)
        assert g.jump_t <= 0.0
        places.add((round(g.sx), round(g.sy)))
        for _ in range(int(ad.AHEAD * 60) - 2):
            g.update(1 / 60)
            assert g.alive, (wave, i)
    assert len(places) == 12 and max(x for x, _ in places) - min(x for x, _ in places) > 500


def test_with_no_room_anywhere_it_leads_where_there_is_most(bare):
    g = bare()
    g.rocks = [_rock(x, y) for x in range(40, WIDTH, 110) for y in range(40, HEIGHT, 110)]
    dice = random.Random(2)
    rooms = [g._room(*g._landing(dice)) for _ in range(20)]
    anywhere = [g._room(dice.uniform(80, WIDTH - 80), dice.uniform(80, HEIGHT - 80)) for _ in range(200)]
    assert max(anywhere) < ad.ROOM and min(rooms) > sorted(anywhere)[150]


def test_jumps_go_wrong_as_often_as_the_dial_says(bare):
    g = bare()
    g.wave, g.lives = 9, 10 ** 6
    g.hear = g.feel = lambda *_a, **_k: None
    wrong = 0
    for _ in range(3000):
        g.alive, g.invuln = True, 0.0
        g._arrive()
        wrong += not g.alive
    assert wrong / 3000 == pytest.approx(g.jump_risk, abs=0.03)


def test_whether_a_jump_goes_wrong_does_not_depend_on_the_rocks(bare):
    """In a daily challenge everybody's third jump goes as well as everybody else's."""
    runs = []
    for crowd in (0, 14):
        g, rng = bare(), random.Random(8)
        g.luck, g.lives, g.wave = random.Random(41), 99, 7
        g.rocks = _crowd(g, 14, rng) if crowd else []
        runs.append([])
        for _ in range(60):
            g.alive = True
            g._arrive()
            runs[-1].append((g.alive, g.sang))
    assert runs[0] == runs[1] and {a for a, _ in runs[0]} == {True, False}


# ---------------------------------------------------------------- waves
def _ways(rocks):
    """How many ways the rocks fly, and how closely they keep to them."""
    ways = [math.atan2(r.vy, r.vx) for r in rocks]
    one = [(a - ways[0] + math.pi / 2) % math.tau < math.pi for a in ways]
    off = max(abs((a - ways[0] + math.pi / 2) % math.pi - math.pi / 2) for a in ways)
    return len(set(one)), off


@pytest.mark.parametrize("wave", range(1, 25))
def test_each_of_the_three_waves_in_a_place_is_different(bare, wave):
    g = bare()
    kind = ad.character(wave)
    assert kind == ("field", ("stream", "cross")[wave > 12], "rubble")[(wave - 1) % 3]
    large, middle = min(10, 3 + wave), min(3, (wave - 4) // 2) if wave >= 6 else 0
    all_ways = []
    for _ in range(12):
        g._plan_wave(wave)
        sizes = [r.size for r in g.coming]
        hits = sum((7, 3, 1)[s] for s in sizes)
        ways, off = _ways(g.coming)
        all_ways.append(off)
        assert max(math.hypot(r.vx, r.vy) for r in g.coming) <= 1.25 * ad.CHILD_SPEED[max(sizes)][1] * ad.pace(wave), "and none is faster than you would think"
        if kind == "rubble":
            assert sizes.count(0) == (large + 2) // 3 and sizes.count(1) == 2 * (large - sizes.count(0)) + middle and hits < 7 * large + 3 * middle
        else:
            assert sizes == [0] * large + [1] * middle
        if kind in ("stream", "cross"):
            assert off < 0.4 and ways == (2 if kind == "cross" else 1)
    assert kind in ("stream", "cross") or statistics.median(all_ways) > 0.7, "from everywhere (four rocks may go the same way by chance)"


def test_the_radio_says_what_comes(engine):
    g = _open(engine)
    for wave, words in ((2, "A STREAM"), (3, "RUBBLE"), (4, ""), (14, "TWO STREAMS")):
        g._spawn_wave(wave)
        g.view.hud.news = None
        g.view.hud.event("wave")
        assert g.view.hud.news[:2] == [f"Wave {wave}", words]


def test_the_classic_window_says_it_as_well(bare, monkeypatch):
    g, said = bare(), []
    monkeypatch.setattr(ad.hud, "banner", lambda _surf, words, *_a, **_k: said.append(words))
    for wave in (1, 2, 3, 14):
        g._spawn_wave(wave)
        g.app.step(1)
        g.draw(g.app.canvas) if not said or not said[-1].startswith(f"Wave {wave}") else None
    assert [w for i, w in enumerate(said) if w not in said[:i]] == ["Wave 1", "Wave 2: a stream", "Wave 3: rubble", "Wave 14: two streams"]


# ---------------------------------------------------------------- Zen
def test_the_multiplier_takes_its_time(bare):
    """A hundred rocks make four waves, and half of the three minutes."""
    g, got = bare("Zen"), []
    g.unlock = got.append
    n = 0
    while g.mult < ad.MULT_MOST:
        g._count_more(ad.MULT_ROCK)
        n += 1
        assert ("full_multiplier" in got) == (g.mult >= ad.MULT_MOST) and n < 400
    assert n == 180 and g.mult == 10.0
    g._count_more(ad.MULT_WAVE)
    assert g.mult == 10.0
    assert len(sound.STEPS) == 9 and list(sound.STEPS) == sorted(set(sound.STEPS))
    assert "x10 " in next(a.description for a in INFO.achievements if a.id == "full_multiplier")


def test_it_never_looks_like_ten_before_it_is(bare):
    """However many ships are lost on the way."""
    g, rng = bare("Zen"), random.Random(6)
    g.hear = g.feel = lambda *_a, **_k: None
    tops = 0
    for _ in range(6000):
        if rng.random() < 1 / 70:
            g._kill_ship("large")
            g.alive = True
        else:
            g._count_more(ad.MULT_WAVE if rng.random() < 1 / 25 else ad.MULT_ROCK)
        assert (f"{g.mult:.1f}" == "10.0") == (g.mult == ad.MULT_MOST), g.mult
        tops += g.mult == ad.MULT_MOST
    assert tops > 20


# ---------------------------------------------------------------- every computer
@pytest.mark.parametrize("fps", [20, 24, 30, 45, 60, 75, 90, 120, 144, 240])
def test_the_rate_of_fire_does_not_depend_on_the_computer(bare, fps):
    g = bare()
    g.keys["fire"] = True
    shots, fire = [0], g._fire
    g._fire = lambda: (shots.__setitem__(0, shots[0] + 1), fire())
    clock, left = 0.0, 0.0
    while clock < 10.0:
        t = 1000.0 / fps + left                     # (a clock counts whole milliseconds)
        left = t - int(t)
        g.bullets.clear()                           # (there is a limit to how many fly at a time)
        g.update(int(t) / 1000.0)
        clock += int(t) / 1000.0
    assert abs(shots[0] - 10.0 / ad.FIRE_CD) <= 1.5, fps


def test_a_rest_does_not_save_up_shots(bare):
    g = bare()
    for _ in range(200):
        g.update(1 / 60)
    g.keys["fire"] = True
    for _ in range(13):                             # 0.22 s: one at once and one more
        g.update(1 / 60)
    assert g.shots == 2


@pytest.mark.parametrize("fps", [20, 30, 60])
def test_no_shot_jumps_over_a_small_rock(bare, fps):
    """Hit in the middle, from every distance."""
    g = bare()
    for i in range(40):
        g.sx, g.sy, g.sang, g.svx, g.svy = 100.0, 300.0, 0.0, 0.0, 0.0
        rock = _rock(400.0 + 1.3 * i, 300.0, size=2)
        g.rocks, g.bullets = [_rock(1150.0, 640.0), rock], []
        g.fire_cd = 0.0
        g._fire()
        for _ in range(fps * 7 // 10):
            g.update(1 / fps)
        assert rock not in g.rocks, i


def test_a_press_is_one_jump_however_long_the_frame(bare, monkeypatch):
    """A press just before a jump is ready is remembered, used as soon as it is, and used once."""
    monkeypatch.setattr(ad.AstroDrift, "jump_risk", 0.0)
    g, heard = bare(), []
    g.hear = lambda name, *_a, **_k: heard.append(name)
    g.keys["jump"], g.jump_cd = True, 0.03
    g.update(0.05)
    assert g.jumps == 1 and g.jump_t > 0.0
    g.keys["jump"] = False
    for _ in range(100):                             # five seconds: long enough for the next jump to be ready
        g.invuln = 1.0
        g.update(0.05)
    assert g.jumps == 1 and g.jump_cd == 0.0
    assert heard.count("ad_jump") == 1 and "ad_wait" not in heard


# ---------------------------------------------------------------- the measurements themselves
def _tool():
    spec = importlib.util.spec_from_file_location("astro_drift_playtest", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_made_up_players_play_the_same_run_twice():
    tool = _tool()
    a, b = (tool.play(("novice", "Classic", 3, {"longest": 45.0})) for _ in range(2))
    assert a == b and a["time"] > 5.0 and a["kills"] > 3 and math.isfinite(a["score"])


def test_the_report_has_a_table_for_every_part(monkeypatch):
    tool = _tool()
    real = tool.play(("average", "Classic", 3, {"longest": 60.0}))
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
    assert heads == ["Classic", "Zen", "What takes ships", "Trophies", "Wave by wave", "From a novice (0) to an expert (1), and beyond", "Jumps", "Hunting saucers", "A new ship",
                     "Keys or mouse", "Slower and faster computers", "Daily challenges"]
    rows = [r for r in text.splitlines() if r.startswith("|")]
    for a, b in zip(rows, rows[1:], strict=False):
        assert a.count("|") == b.count("|") or "---" not in b, "every row has a cell for every column"
    args.only = "mouse"
    assert set(tool.measure(args)) == {"mouse"}
