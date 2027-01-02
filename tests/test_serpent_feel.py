"""How Serpent feels: a quiet house in which every moment is heard once, a head that opens its mouth before it bites, and visitors that never
get in front of the floor."""

import itertools
import math
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.core import mix, recorded
from arcadium.games.base import by_id
from arcadium.games.serpent import art3d, effects3d, life3d, serpent3d, sound, surfaces3d, view3d
from arcadium.games.serpent import game as R
from arcadium.games.serpent.layouts import COLS, LAYOUTS, ROWS

from .test_serpent_3d import _open, _picture, _pixel, _seen, engine  # noqa: F401 - the engine window is the same one

INFO = by_id("serpent")
MODES = ("Classic", "Wrap", "Maze")
HEARD = ("sp_bite", "sp_gold", "sp_snail", "sp_awake", "sp_gone", "sp_faster", "sp_close", "sp_warn", "sp_pots", "sp_wall", "sp_pot", "sp_body", "sp_leaves", "sp_lost")


@pytest.fixture(scope="module")
def tools():
    path = str(Path(__file__).resolve().parents[1] / "tools")
    sys.path.insert(0, path)
    try:
        import serpent_shots

        yield serpent_shots
    finally:
        sys.path.remove(path)


@pytest.fixture(autouse=True)
def _hands_off(app):
    """Whatever a test has put in the place of the ears and the gamepad is gone afterwards."""
    yield
    app.audio.__dict__.pop("play", None)
    app.input.__dict__.pop("rumble", None)


def _listen(app, mode="Classic", body=None, items=(), place=False):
    """A run, and everything that it asks to be heard: (seconds, name, volume, pitch, pan), and felt: (seconds, kind)."""
    app.launch(INFO, mode, replace=app.current_game is not None)
    g = app.current_game
    g.items.clear()
    g._begin((1, 0))
    g.steps = 9
    if body:
        g.body = list(body)
        g.h_old, g.t_old = g.body[1], g.body[-1]
    for kind, pos in items:
        g.items.append(R.Item(kind, pos, {R.GOLD: 8.0, R.SLOW: 10.0}.get(kind)))
        g.items[-1].age, g.items[-1].born = 1.0, None
    g.soon.clear()
    said, felt = [], []
    app.audio.play = lambda name, volume=1.0, pitch=1.0, pan=0.0, **_k: said.append((g.time, name, volume, pitch, pan))
    feel = g.feel
    g.feel = lambda kind, k=1.0: (felt.append((g.time, kind)), feel(kind, k))
    if not place:
        g.place.update = lambda *_a: None
    return g, said, felt


def _go(g, seconds, step=1 / 120, until=None):
    for _ in range(round(seconds / step)):
        g.update(step)
        if until and until():
            return True
    return False


def _names(said):
    return [s[1] for s in said]


# ---------------------------------------------------------------- what there is to be heard
def test_every_sound_is_a_recording_with_a_role():
    takes = recorded.effects()
    wanted = {*sound.SHOTS, *(f"sp_{n}" for names in sound.PLACE.values() for n in names.split()), *(f"sp_{k}_{h}" for k in ("turn", "fall") for h in sound.PLACE)}
    assert wanted <= set(takes)
    assert {n for n in takes if n.startswith("sp_")} - wanted <= {"sp_moth"} | wanted
    assert all(mix.role_of(f"sp_{n}") == "place" for names in sound.PLACE.values() for n in names.split())
    assert {mix.role_of(f"sp_{h}") for h in ("wall", "pot", "body")} == {"alarm"} and mix.role_of("sp_gold") == "reward"
    assert all(mix.role_of(f"sp_{k}_{h}") == "routine" for k in ("turn", "fall") for h in sound.PLACE)
    assert len(takes["sp_bite"]) >= 5 and min(len(takes[f"sp_turn_{h}"]) for h in sound.PLACE) >= 4, "nothing that is heard all the time is always the same"


def test_there_is_no_song_and_nothing_runs_on(app):
    for mode in MODES:
        app.launch(INFO, mode, replace=app.current_game is not None)
        g = app.current_game
        assert g.music is None and g.instead == sound.INSTEAD
        app.step(30, 1 / 30)
        assert app.audio.loops_playing() == []
    assert "serpent" not in recorded.SONGS
    app.back_to_hub()


def test_a_house_is_silent_most_of_the_time():
    """One thing at a time, with a pause after it, and never the same one over and over."""
    long, clock = {}, [0.0]
    for where in sound.PLACE:
        said = []
        g = SimpleNamespace(hear=lambda name, _volume, pan, after, said=said: said.append((clock[0] + after, name, pan)), heard=lambda _n, pan: pan)
        place = sound.Place(where, random.Random(3))
        clock[0] = 0.0
        while clock[0] < 600:
            place.update(g, 1 / 30)
            clock[0] += 1 / 30
        assert {n for _t, n, _p in said} == {f"sp_{n}" for n in sound.PLACE[where].split()}
        for (a, name, _p), (b, _n, _q) in zip(said, said[1:], strict=False):
            long.setdefault(name, max(_seconds(f) for f in recorded.effects()[name]))
            assert b - a > min(1.0, long[name] * 0.6), (name, b - a)
        busy = sum(long.get(n, 1.0) for _t, n, _p in said)
        assert busy < 0.45 * 600, f"{where}: {busy:.0f} of 600 seconds"
        in_a_row = max(sum(1 for _ in run) for _n, run in itertools.groupby(n for _t, n, _p in said))
        assert in_a_row <= 2
        assert min(p for *_x, p in said) < -0.3 and max(p for *_x, p in said) > 0.3


def _seconds(path) -> float:
    import pygame

    if not pygame.mixer.get_init():
        pygame.mixer.init(44100, -16, 2)
    return pygame.mixer.Sound(str(path)).get_length()


def test_what_is_heard_does_not_change_what_is_played(app):
    runs = []
    for seed in (1, 2):
        g, _said, _felt = _listen(app, "Classic", place=True)
        g.dice, g.fallen = 5, 0
        g.place = sound.Place("palm", random.Random(seed))
        g._spawn_apple()
        _go(g, 1.5)
        g._spawn_apple()
        runs.append([i.pos for i in g.items] + [g.body[0]])
    assert runs[0] == runs[1]
    app.back_to_hub()


# ---------------------------------------------------------------- every moment, once
def test_a_bite_is_heard_once_and_higher_with_every_one_in_a_row(app):
    pitches = []
    for streak in range(7):
        g, said, felt = _listen(app, "Classic", [(10 - i, 9) for i in range(4)], [(R.APPLE, (11, 9))])
        g.streak, g.streak_t = streak, 4.0
        _go(g, 0.18)
        bites = [s for s in said if s[1] == "sp_bite"]
        assert len(bites) == 1 and [k for _t, k in felt if k == "bite"] == ["bite"]
        pitches.append(bites[0][3])
    assert pitches[0] == 1.0 and all(b > a for a, b in zip(pitches[:5], pitches[1:5], strict=False)) and pitches[4] == pitches[6]
    assert sound.bite(99) < 1.3, "it stays the same animal"
    app.back_to_hub()


@pytest.mark.parametrize("mode, house", [("Classic", "palm"), ("Wrap", "lily"), ("Maze", "night")])
def test_a_turn_sounds_of_the_floor(app, mode, house):
    g, said, felt = _listen(app, mode, [(10 - i, 9) for i in range(4)])
    g.obstacles = frozenset()
    g._queue_dir((0, 1))
    _go(g, 0.3)
    assert [n for n in _names(said) if "turn" in n] == [f"sp_turn_{house}"] and ("turn" in [k for _t, k in felt])
    app.back_to_hub()


def test_a_turn_at_the_last_moment_is_told_from_one_in_good_time(app):
    for late, want in ((0.2, "sp_turn_palm"), (0.9, "sp_close")):
        g, said, felt = _listen(app, "Classic", [(COLS - 1 - i, 9) for i in range(4)])
        told = []
        g._tell = lambda kind, told=told, **_k: told.append(kind)
        g.acc = late * g.interval()
        g._queue_dir((0, 1))
        _go(g, 0.3, until=lambda g=g: g.dir == (0, 1))
        assert [n for n in _names(said)] == [want] and told == [{"sp_close": "close"}.get(want, "turn")]
        assert ("close" in [k for _t, k in felt]) == (want == "sp_close") and not g.dying
    g, said, _felt = _listen(app, "Classic", [(10 - i, 9) for i in range(4)])
    g.acc = 0.9 * g.interval()
    g._queue_dir((0, 1))
    _go(g, 0.3)
    assert "sp_close" not in _names(said), "nothing was in its way"
    app.back_to_hub()


def test_a_fruit_is_heard_when_it_is_seen_to_land(app):
    assert abs(sound.LAND - view3d.FALL) < 0.05
    g, said, _felt = _listen(app, "Classic", [(3 - i, 2) for i in range(3)])
    it = R.Item(R.APPLE, (20, 9))
    g.items.append(it)
    t0 = g.time
    _go(g, 1.0)
    falls = [s for s in said if s[1] == "sp_fall_palm"]
    assert len(falls) == 1 and abs(falls[0][0] - t0 - sound.LAND) < 0.03 and falls[0][4] > 0.1, "from the right, where it lies"
    it.pos, it.born = (2, 9), it.age                              # a pot comes up under it
    _go(g, 0.6)
    falls = [s for s in said if s[1] == "sp_fall_palm"]
    assert len(falls) == 2 and falls[1][4] < -0.1
    app.back_to_hub()


def test_gold_slowness_and_waking_up(app):
    g, said, felt = _listen(app, "Classic", [(3 - i, 9) for i in range(3)], [(R.GOLD, (4, 9)), (R.SLOW, (6, 9)), (R.APPLE, (9, 9))])
    g._spawn_apple = g._maybe_spawn_bonus = lambda: None         # (what comes next could fall right in its way)
    _go(g, 2.2)
    names = _names(said)
    assert names.index("sp_gold") < names.index("sp_snail") < names.index("sp_bite")
    slow = next(s for s in said if s[1] == "sp_bite")
    assert slow[3] == pytest.approx(sound.SLOW * sound.bite(g.streak)), "everything is deeper"
    assert next(s for s in said if s[1] == "sp_gold")[3] == 1.0 == next(s for s in said if s[1] == "sp_snail")[3]
    g.slow_t = 0.05
    said.clear()
    _go(g, 0.1)
    assert _names(said).count("sp_awake") == 1 and {"gold", "slow", "awake"} <= {k for _t, k in felt}
    app.back_to_hub()


def test_it_only_rattles_while_it_still_gets_faster(app):
    for eaten, faster in ((3, True), (4, False), (27, True), (31, False), (59, False)):
        g, said, _felt = _listen(app, "Classic", [(10 - i, 9) for i in range(4)], [(R.APPLE, (11, 9))])
        g.eaten, g.speed_level = eaten, min(R.TOP, 1 + eaten // 4)
        g._spawn_apple = g._maybe_spawn_bonus = lambda: None     # (what comes next could fall right in its way)
        before = g.interval()
        told = {}
        g._tell = lambda kind, told=told, **kw: told.update({kind: kw})
        _go(g, 0.7)
        assert g.eaten == eaten + 1 and ("sp_faster" in _names(said)) is faster is ("faster" in told) and g.speed_level <= R.TOP
        assert not faster or g.interval() < before
    app.back_to_hub()


def test_the_maze_says_when_it_moves(app):
    g, said, felt = _listen(app, "Maze", [(12 - i, 9) for i in range(4)], [(R.APPLE, (13, 9))])
    g.obstacles, g.eaten = frozenset(), 4
    _go(g, 3.0, until=lambda: g.stage and g.incoming is None)
    t = {n: when for when, n, *_x in said}
    assert 1.5 < t["sp_pots"] - t["sp_warn"] < 2.1 and {"warn", "pots"} <= {k for _t, k in felt}
    assert max(_seconds(f) for f in recorded.effects()["sp_warn"]) < t["sp_pots"] - t["sp_warn"], "the one is over before the other"
    app.back_to_hub()


@pytest.mark.parametrize("hit", ["wall", "pot", "body"])
def test_the_end_is_a_blow_then_leaves_then_a_door(app, hit):
    body = [(COLS - 1 - i, 9) for i in range(4)] if hit == "wall" else [(10 - i, 9) for i in range(4)] if hit == "pot" else [(10, 9), (9, 9), (8, 9), (8, 10), (8, 11), (9, 11), (10, 11), (11, 11), (11, 10), (11, 9), (11, 8), (11, 7)]
    g, said, felt = _listen(app, "Classic", body)
    app.storage.submit("serpent", 10 ** 7, "Classic", True)
    g.obstacles = frozenset({(11, 9)}) if hit == "pot" else frozenset()
    g.hear("sp_faster", after=0.5)                                # something that was on its way is forgotten
    _go(g, 3.0, until=lambda: app.top is not g)
    said = [s for s in said if s[1].startswith("sp_") and "turn" not in s[1]]
    assert _names(said) == [f"sp_{hit}", "sp_leaves", "sp_lost"] and [k for _t, k in felt] == ["crash"], "all of it before the results take over"
    t = [s[0] for s in said]
    assert abs(t[1] - t[0] - sound.LEAVES) < 0.1 and abs(sound.LEAVES - view3d.BUMP) < 0.05, "leaves are heard when they are seen"
    app.back_to_hub()


def test_a_new_best_is_told_by_the_results_and_not_twice(app):
    g, said, _felt = _listen(app, "Classic", [(COLS - 1 - i, 9) for i in range(4)])
    g.score = 10 ** 8
    _go(g, 3.0)
    assert "sp_lost" not in _names(said) and sound.INSTEAD["powerup"] == "sp_best" and sound.INSTEAD["lose"] is None
    app.back_to_hub()


# ---------------------------------------------------------------- the gamepad
def test_what_matters_more_is_not_cut_short(app):
    g, _said, _felt = _listen(app, "Classic")
    shaken = []
    app.input.rumble = lambda low, high, ms: shaken.append((low, high, ms))
    g.felt = [0, 0.0]
    R.Serpent.feel(g, "crash")
    R.Serpent.feel(g, "turn")
    assert len(shaken) == 1
    g.felt[1] -= 0.5
    R.Serpent.feel(g, "turn")
    R.Serpent.feel(g, "bite", 0.5)
    assert len(shaken) == 3 and shaken[2][0] == pytest.approx(sound.RUMBLE["bite"][0] * 0.5)
    assert all(0 <= low <= 1 and 0 <= high <= 1 and 0 < ms < 1000 for low, high, ms, _w in sound.RUMBLE.values())
    assert max(sound.RUMBLE.values(), key=lambda r: r[3]) is sound.RUMBLE["crash"]
    code = Path(R.__file__).read_text(encoding="utf-8")
    assert all(f'self.feel("{k}"' in code for k in sound.RUMBLE), "none of them is never felt"
    app.back_to_hub()


# ---------------------------------------------------------------- its head
def test_its_jaws_are_its_head_cut_in_two():
    whole = np.asarray(serpent3d.skull().positions)
    crown, chin, roof, bed = serpent3d.jaws()
    a, b = (np.asarray(h.positions) for h in (crown, chin))
    have = {tuple(np.round(p, 6)) for p in np.concatenate([a, b])}
    assert {tuple(np.round(p, 6)) for p in whole} == have, "shut, nobody sees that there are two"
    for half in (crown, chin, roof, bed):
        p, i = np.asarray(half.positions), np.asarray(half.indices)
        assert np.isfinite(p).all() and np.isfinite(half.normals).all() and np.isfinite(half.uvs).all() and i.max() < len(p)
    assert np.asarray(crown.normals)[:, 1].mean() > 0.3 > -0.3 > np.asarray(chin.normals)[:, 1].mean()
    assert np.asarray(roof.normals)[:, 1].mean() < -0.5 and np.asarray(bed.normals)[:, 1].mean() > 0.5


def _bites(app, calm=False, wall=False):
    g, s, it = _seen(app, "Classic")
    g._begin((1, 0))
    g.steps, s.swung = 20, 9.0
    x = COLS - 2 if wall else 10
    g.body = [(x - i, 9) for i in range(6)]
    g.items = [R.Item(R.APPLE, (x + 1, 9))]
    g.items[0].age = 1.0
    return g, s, it


def test_its_mouth_opens_before_a_fruit_and_shuts_after_it(app):
    g, s, it = _bites(app)
    open_, shut_at = [], None
    for _ in range(120):
        g.acc += 1 / 240
        if g.acc >= g.interval():
            g.acc -= g.interval()
            g._step()
        s.step(g, 1 / 240)
        s.pose(g, it)
        open_.append((g.steps, g.acc / g.interval(), it.how["gape"]))
        if g.eaten and shut_at is None and it.how["gape"] < 0.05:
            shut_at = s.bite
    before = [o for n, _k, o in open_ if n == 20]
    assert before[0] == 0.0 and before[-1] > 0.95 and all(b >= a for a, b in zip(before, before[1:], strict=False))
    assert shut_at is not None and shut_at < view3d.SHUT + 0.03
    chew = [o for n, _k, o in open_ if n > 20]
    assert 0.2 < max(chew[40:]) < 0.5, "and it chews once more"
    app.back_to_hub()


def test_it_does_not_open_its_mouth_for_nothing_or_when_it_ought_to_be_calm(app):
    for calm, fruit in ((False, False), (True, True)):
        g, s, it = _bites(app)
        if not fruit:
            g.items = []
        for k in np.linspace(0, 0.99, 30):
            g.acc = k * g.interval()
            s.step(g, 1 / 60, calm)
            s.pose(g, it, calm)
            assert it.how["gape"] == 0.0 and it.how["nod"] == 0.0
    app.back_to_hub()


def test_it_never_darts_into_a_wall(app):
    """A fruit in the last cell: it stretches out for it, and its nose still stays on this side of the edge."""
    g, s, it = _bites(app, wall=True)
    while not g.dying:
        g.update(1 / 240)
        if g.dying:
            break
        s.step(g, 1 / 240)
        s.pose(g, it)
        assert it.head[0] + view3d.NOSE <= COLS - 0.5 + 1e-6, (g.steps, g.acc / g.interval())
    assert g.eaten == 1
    app.back_to_hub()


def test_it_shuts_its_eyes_now_and_then_and_when_it_is_hurt(app):
    g, s, it = _bites(app)
    g.items = []
    g.blink_t = 1.0
    s.step(g, 1 / 60)
    s.pose(g, it)
    assert it.how["shut"] == 0.0
    g.blink_t = -0.05
    s.pose(g, it)
    assert it.how["shut"] == 1.0
    app.back_to_hub()


def test_light_runs_along_it_from_its_head_to_its_tail(app):
    for cells in (5, 30, 90):
        g, s, it = _bites(app)
        g.body = [(x if y % 2 == 0 else COLS - 1 - x, y) for y in range(ROWS) for x in range(COLS)][:cells]
        s.event("eat", item=R.Item(R.APPLE, (1, 1)), streak=3)
        where, t = [], 0.0
        while s.gleams:
            s.pose(g, it)
            where += [d for d, _c in it.how["gleams"]]
            s.step(g, 1 / 60)
            t += 1 / 60
            assert t < 5
        assert all(b > a for a, b in zip(where, where[1:], strict=False)) and where[0] < 1.0 and where[-1] > cells * 0.9
        assert t >= view3d.RUN - 0.05
    for n in range(8):
        s.event("eat", item=R.Item(R.APPLE, (n, 1)), streak=5)
    assert len(s.gleams) <= 3, "never more than that is drawn"
    app.back_to_hub()


def test_the_end_of_its_tail_rattles_and_lies_still_again():
    row = [(20 - i, 9) for i in range(12)]
    still = np.asarray(serpent3d.body(row, 0.4, 11.3).positions)
    shaken = np.asarray(serpent3d.body(row, 0.4, 11.3, rattle=(0.16, 1.0)).positions)
    moved = np.linalg.norm(still - shaken, axis=1).reshape(-1, serpent3d.SIDES + 1).max(axis=1)
    assert moved[: len(moved) // 2].max() < 1e-9 and 0.005 < moved.max() < 0.16 * art3d.CELL * 1.2


def test_a_sleeve_lies_close_around_it():
    skin = serpent3d.body([(20 - i, 9) for i in range(12)], serpent3d.BEHIND, 11.3, 0.0, 3.0)
    ring = serpent3d.sleeve(skin, 5.0, 1.5, 0.004)
    p, q = np.asarray(skin.positions), np.asarray(ring.positions)
    far = np.sqrt(((q[::7, None] - p[None]) ** 2).sum(axis=2)).min(axis=1)
    assert far.min() > 0.001 and far.max() < 0.0045
    v = np.asarray(ring.uvs)[:, 1]
    assert 0.0 <= v.min() < 0.06 and 0.94 < v.max() <= 1.0
    assert np.asarray(ring.indices).max() < len(q) and 2.5 * art3d.CELL < np.ptp(q[:, 0]) < 3.1 * art3d.CELL
    assert serpent3d.sleeve(skin, 40.0) is None, "behind its tail there is nothing"


# ---------------------------------------------------------------- what stays behind for a while
def test_juice_dries_and_water_keeps_none(app):
    for mode, stains in (("Classic", 1), ("Maze", 1), ("Wrap", 0)):
        g, s, _it = _seen(app, mode)
        g.items.clear()
        s.event("eat", item=R.Item(R.APPLE, (5, 5)), streak=1)
        assert len(s.fx.stains) == stains
        s.event("eat", item=R.Item(R.SLOW, (6, 5)), streak=0)
        assert len(s.fx.stains) == stains, "a snail leaves none"
        for _ in range(int(effects3d.STAY * 30) + 2):
            s.fx.update(1 / 30)
        assert not s.fx.stains
    fx = effects3d.Effects(1.0, 1)
    for i in range(40):
        fx.stain(0, 0, (255, i, 0))
    assert len(fx.stains) <= 14
    app.back_to_hub()


def test_the_blow_takes_the_colour_for_a_moment(app):
    look = art3d.LOOKS["palm"]
    usual, hit = view3d.post(look), view3d.post(look, 0.0, 1.0)
    assert hit["saturation"] < 0.7 * usual["saturation"] and view3d.post(look, 0.0, 0.0, 1.0)["saturation"] > usual["saturation"]
    g, s, _it = _seen(app, "Classic")
    s.event("bump", cell=(1, 1), hit="wall")
    assert s.shock == 1.0
    for _ in range(150):
        s.step(g, 1 / 60)
    assert s.shock < 0.02
    app.back_to_hub()


# ---------------------------------------------------------------- who else is there
def _floor_cell(x, y, z):
    """Which cell something is seen in front of."""
    cam = art3d.camera()
    return art3d.on_floor(cam, 16 / 9, *art3d.on_screen(cam, 16 / 9, x, y, z))


@pytest.mark.parametrize("house", art3d.HOUSES)
def test_nobody_is_ever_in_front_of_the_floor(house):
    names = sound.PLACE[house].split()
    seen = set()
    for seed in range(4):
        life, rng, t = life3d.Life(house, seed), random.Random(seed), 0.0
        while t < 40:
            if rng.random() < 0.03:
                life.heard(rng.choice(names), rng.choice((-0.6, 0.6)))
            if rng.random() < 0.002:
                life.scare()
            life.step(0.1)
            t += 0.1
            for name, places, _tints in life.cast():
                seen.add(name)
                for m in places if name != "sky" else ():
                    col, row = _floor_cell(*m[:3, 3])
                    assert not (-0.4 < col < COLS - 0.6 and -0.4 < row < ROWS - 0.6), (name, t, col, row)
            for (x, y, z), _size, _tint in life.lights():
                col, row = _floor_cell(x, y, z)
                assert not (-0.4 < col < COLS - 0.6 and -0.4 < row < ROWS - 0.6), ("a firefly", t, col, row)
    assert {"palm": {"gecko", "wing", "leaf", "sky"}, "lily": {"koi", "frog", "needle", "veil"}, "night": {"frog", "wing", "leaf", "sky"}}[house] <= seen


def test_one_sees_the_fireflies():
    """They are where the picture shows something, and a few of them always shine."""
    life, cam = life3d.Life("night", 3), art3d.camera()
    for _ in range(60):
        life.step(0.5)
        places = [art3d.on_screen(cam, 16 / 9, *at) for at, _s, tint in life.lights() if tint[1] > 0.8]
        assert sum(0.01 < u < 0.99 and 0.01 < v < 0.99 for u, v in places) >= 3


@pytest.mark.parametrize("house", art3d.HOUSES)
def test_whoever_is_heard_is_on_that_side(house):
    for name in set(sound.PLACE[house].split()) - {"gecko"}:
        for pan in (-0.6, 0.6):
            life = life3d.Life(house, 5)
            for _ in range(20):
                life.step(0.1)
            got = life.heard(name, pan)
            assert -0.8 <= got <= 0.8
            if name != "fish":                                    # (a fish comes up where it happens to be)
                assert got * pan > 0, name


def test_the_gecko_is_heard_from_where_it_sits():
    life = life3d.Life("palm", 2)
    for _ in range(30):
        pan = life.heard("gecko", 0.6)
        x = life3d.round_the_floor(life.gecko[0], art3d.KERB / 2)[0]
        assert pan * x >= 0
        for _ in range(20):
            life.step(0.05)
        x, z, _w = life3d.round_the_floor(life.gecko[0], art3d.KERB / 2)
        assert abs(x) > art3d.WIDE or abs(z) > art3d.DEEP


def test_calm_visitors_hold_still():
    for house in art3d.HOUSES:
        life = life3d.Life(house, 1)
        before = [np.array(p) for _n, p, _t in life.cast()]
        for name in sound.PLACE[house].split():
            life.heard(name, 0.5, calm=True)
        for _ in range(30):
            assert life.step(0.1, calm=True) == [] or house == "never"
        after = [np.array(p) for _n, p, _t in life.cast()]
        assert len(before) == len(after) and not life.sky and not life.leaves


def test_everybody_has_a_sound_shape():
    shapes = {"gecko": life3d.gecko(), "koi": life3d.koi(), "frog": life3d.frog(), "wing": life3d.wing(0.05, 0.05), "body": life3d.body(0.1, 0.005)}
    for name, data in shapes.items():
        p, i = np.asarray(data.positions), np.asarray(data.indices)
        assert np.isfinite(p).all() and len(i) % 3 == 0 and i.max() < len(p) and 0.01 < np.ptp(p, axis=0).max() < 0.5, name
    assert surfaces3d.splat().shape == (128, 128, 4) and surfaces3d.glow()[0, 0].max() < 8 and surfaces3d.band()[0].max() < 8


# ---------------------------------------------------------------- in the engine window (GPU)
def test_one_sees_into_its_mouth(engine):  # noqa: F811
    """It comes towards us with its mouth open: there is pink where its head was green."""
    pics = []
    for fruit in (True, False):
        g = _open(engine, "Classic", [(12, 9 - i) for i in range(6)], [(R.APPLE, (12, 10))] if fruit else [], direction=(0, 1))
        g.place.update = lambda *_a: None
        g.acc = 0.8 * g.interval()
        g.view.sight.step(g, 1 / 600)
        g.view.sight.step = lambda *_a: None
        del g.view.shoot
        engine.step(1, 1 / 2000)
        pics.append((_picture(engine), g))
    x, y = _pixel(pics[0][1], 12, 9.95, 0.03)
    for pic, want in zip(pics, (True, False), strict=True):
        part = pic[0][y - 14:y + 6, x - 9:x + 10]
        pink = (part[..., 0] > 150) & (part[..., 1] < part[..., 0] * 0.66) & (part[..., 2] > part[..., 1] * 0.8)
        assert bool(pink.sum() > 6) is want


@pytest.mark.parametrize("mode", MODES)
def test_the_visitors_are_drawn_and_heard_where_they_are(engine, mode):  # noqa: F811
    g = _open(engine, mode, [(15 - i, 9) for i in range(6)], draw=True)
    asked = []
    g.hear = lambda name, *_a, pan=0.0, **_k: asked.append((name, pan))
    place = sound.Place(g.house, random.Random(1))
    g.place.update = lambda *_a: None
    for _ in range(40):
        place.wait = 0.0
        place.update(g, 1 / 60)
        g.view.sight.life.step(0.2)
    assert {n for n, _p in asked} == {f"sp_{n}" for n in sound.PLACE[g.house].split()}
    for name in dict.fromkeys(sound.PLACE[g.house].split()):
        g.view.heard(name, 0.5)
    engine.step(1, 1 / 60)
    assert engine.engine.ctx.error == "GL_NO_ERROR"


def test_a_whole_run_with_everything_in_it_has_no_errors(engine, tools):  # noqa: F811
    g = _open(engine, "Maze", draw=False)
    g.obstacles = LAYOUTS[1] - set(g.body)
    g._spawn_apple()
    for i in range(1400):
        d = tools.find(g) if not g.queue and not g.dying and g.eaten < 7 else None
        if d and d != g.dir:
            g._queue_dir(d)
        if i % 200 == 199:
            g.view.__dict__.pop("shoot", None)
        engine.step(1, 1 / 60)
        g.view.shoot = lambda *_a: None
        if g.over and engine.top is not g:
            break
    assert g.dying and g.eaten >= 7 and engine.engine.ctx.error == "GL_NO_ERROR" and math.isfinite(g.view.sight.time)
