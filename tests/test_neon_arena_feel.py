"""Neon Arena's feel: every sound is there and clean, each moment is heard and felt once, the ship has weight and the glass
gives but the game never changes for it, the lights go out and come on as they are heard, and whoever lives in the yard is
seen where they are heard and never in the way."""

import ast
import math
import random
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.games.base import by_id
from arcadium.games.neon_arena import art3d, effects3d, life3d, motion3d, sound, yard3d
from arcadium.games.neon_arena import game as ng

from .test_neon_arena_3d import _enemy, _open, _until, engine  # noqa: F401 - the engine window, once for these tests too

ASSETS = Path(ng.__file__).parents[2] / "assets" / "audio"
HUMS = {"ne_swarm", "ne_pull", "ne_fly"}


def test_the_target_scene_can_be_played():
    """Its stand-in for keyboard, mouse and gamepad knows everything the game asks for: rumble as well."""
    source = (Path(ng.__file__).parents[3] / "tools" / "demos" / "neon_arena_target.py").read_text()
    hands, = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "Hands"]
    knows = {n.name for n in ast.walk(hands) if isinstance(n, ast.FunctionDef)} | {n.attr for n in ast.walk(hands) if isinstance(n, ast.Attribute)}
    assert set(re.findall(r"\b(?:self\.input|inp)\.(\w+)", Path(ng.__file__).read_text())) <= knows


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    assert set(sound.loops()) == {sound.air(p) for p in sound.BEDS} | HUMS
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.6 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    assert set(art3d.QUARTERS) == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR)
    asked = {name for what, _least, _most in sound.FAR.values() for name, _v in what} | set(sound.SOON)
    asked |= set(re.findall(r'"(ne_[a-z]+)"', Path(ng.__file__).read_text()))
    assert asked == set(sound.SHOTS) | HUMS
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 6.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


def test_every_recording_belongs_to_a_sound():
    """A file nobody asks for would never be heard, and its sound would stay a synthesized one."""
    takes = {f.name.split(".")[0] for f in (ASSETS / "sfx").glob("ne_*.ogg")}
    assert takes <= set(sound.SHOTS) and set(sound.SOON) <= takes
    assert {f.stem for f in (ASSETS / "loops").glob("ne_*.ogg")} <= set(sound.loops())


def test_the_gamepad_can_do_what_it_is_asked():
    for kind, (low, high, ms, weight) in ng.RUMBLE.items():
        assert 0.0 <= low <= 1.0 and 0.0 <= high <= 1.0 and max(low, high) > 0.1 and 40 <= ms <= 650 and weight >= 0, kind
    asked = set(re.findall(r'self\.feel\("(\w+)"', Path(ng.__file__).read_text()))
    assert asked | {"on", "off", "smash", "snake", "burst"} == set(ng.RUMBLE)


# ---------------------------------------------------------------- when they are heard, and what the gamepad does
class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.g = g
        self.loops, self.plays, self.rumbles = {}, [], []
        monkeypatch.setattr(g.app.audio, "loop", self._loop)
        monkeypatch.setattr(g.app.audio, "play", self._play)
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def _loop(self, key, _make, volume, pan=0.0):
        assert 0.0 < volume <= 1.0 and -1.0 <= pan <= 1.0, key
        self.loops[key] = (volume, pan)

    def _play(self, name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0):
        if name.startswith("ne_"):                                           # (menus and trophies have sounds of their own)
            assert 0.0 < volume <= 1.0 and 0.4 < pitch < 2.6 and -1.0 <= pan <= 1.0, (name, volume, pitch, pan)
            self.plays.append((name, volume, pitch, pan))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]

    @property
    def names(self):
        return [p[0] for p in self.plays]

    def clear(self):
        self.loops, self.plays, self.rumbles = {}, [], []


def _field(app, foes=(), level=2.0, mode="Survival", ship=(640, 390)):
    """A game in the classic window with these enemies, and nobody else to come."""
    app.settings["reduced_motion"] = False
    app.storage.game("neon_arena")["seen_help"] = True
    app.launch(by_id("neon_arena"), mode)
    g = app.current_game
    g.started, g.invuln = True, 0.0
    if g.waves_mode:
        g._start_wave(int(level))
    else:
        g.play_t = (level - 1) * 45.0
    g.queue, g.spawns, g.dir_t = [], [], 1e9
    g.enemies = [_enemy(g, *f) for f in foes]
    g.px, g.py = ship
    g._letters = int(level) - 1
    g._far_t = 1e9                                          # nothing far off, unless it is what the test is about
    g._soon = []
    g._read_input = lambda: (0.0, 0.0, None, False, False)
    return g


def _pass(g, seconds):
    for _ in range(round(seconds * 60)):
        g.update(1 / 60)


def test_what_is_coming_is_heard_before_it_can_hurt(app, monkeypatch):
    for kind in "cwsnh":
        g = _field(app)
        ears = _Ears(g, monkeypatch)
        g._announce(kind, 300, 300)
        assert ears.names == (["ne_yawn"] if kind == "h" else ["ne_strike"]) and ears.plays[0][3] < 0.0, "from where it will be"
        _pass(g, ng.SPAWN_TIME[kind] - 0.05)
        assert not g.enemies
        _pass(g, 0.1)
        assert len(g.enemies) == 1 and ears.names.count("ne_catch") == 1


@pytest.mark.parametrize("kind,name", [("c", "ne_pop"), ("w", "ne_pop"), ("s", "ne_smash"), ("n", "ne_smash"), ("h", "ne_burst")])
def test_every_tube_breaks_with_its_own_voice(app, monkeypatch, kind, name):
    g = _field(app, [(kind, 1000, 300)])
    ears = _Ears(g, monkeypatch)
    g._kill_enemy(g.enemies[0])
    got = ears.named(name)
    assert len(got) == 1 and got[0][3] > 0.0, "on the right, where it was"
    felt = {"s": "smash", "n": "snake", "h": "burst"}.get(kind)
    assert ears.rumbles == ([ng.RUMBLE[felt][:3]] if felt else [])


def test_a_ship_that_shoots_does_not_stutter_or_shake(app, monkeypatch):
    g = _field(app)
    g._ear = random.Random(1)                    # (ten shots of its own chance leave one of the three pitches out now and then)
    g._read_input = lambda: (0.0, 0.0, (1.0, 0.0), True, False)
    ears = _Ears(g, monkeypatch)
    _pass(g, 1.0)
    shots = ears.named("ne_shot")
    assert 8 <= len(shots) <= 16 and {p[2] for p in shots} == {0.95, 1.0, 1.06} and not ears.rumbles
    assert len({(round(p[2], 2)) for p in ears.named("ne_rail")}) <= 3, "each pitch is worked out once"


def test_gems_climb_and_start_again(app, monkeypatch):
    g = _field(app)
    ears = _Ears(g, monkeypatch)
    for _ in range(6):
        g._collect([g.px, g.py, 0.0, 0.0, 1.0, 0.0])
        _pass(g, 0.1)
    up = [p[2] for p in ears.named("ne_gem")]
    assert up == [sound.climb(i) for i in range(6)] and up == sorted(up) and len(set(up)) >= 5
    _pass(g, 1.5)
    g._collect([g.px, g.py, 0.0, 0.0, 1.0, 0.0])
    assert ears.named("ne_gem")[-1][2] == up[0]


def test_a_bomb_a_lost_ship_and_the_next(app, monkeypatch):
    g = _field(app, [("c", 400, 300), ("w", 900, 500)])
    ears = _Ears(g, monkeypatch)
    g.bombs = 1
    g._bomb()
    assert ears.names.count("ne_bomb") == 1 and ears.rumbles == [ng.RUMBLE["bomb"][:3]]
    _pass(g, 1.0)
    ears.clear()
    g._read_input = lambda: (0.0, 0.0, None, False, True)
    _pass(g, 0.02)
    assert ears.names == ["ne_empty"] and ears.rumbles == [ng.RUMBLE["empty"][:3]], "there is none left"
    g._read_input = lambda: (0.0, 0.0, None, False, False)
    _pass(g, 0.2)
    ears.clear()
    g._kill_player()
    assert ears.names.count("ne_lost") == 1 and ears.rumbles == [ng.RUMBLE["lost"][:3]]
    _pass(g, 3.0)
    assert g.alive and ears.names.count("ne_back") == 1 and ears.rumbles[-1] == ng.RUMBLE["back"][:3]


def test_a_small_thing_never_cuts_a_big_one_short(app, monkeypatch):
    g = _field(app)
    ears = _Ears(g, monkeypatch)
    g.feel("bomb")
    g.feel("step")
    g.feel("burst")
    assert ears.rumbles == [ng.RUMBLE["bomb"][:3]]
    g.feel("lost")
    assert ears.rumbles[-1] == ng.RUMBLE["lost"][:3]
    _pass(g, 0.8)
    g.feel("step")
    assert ears.rumbles[-1] == ng.RUMBLE["step"][:3], "it is over by now"


def test_each_level_lights_a_letter_and_the_fifth_the_sign(app, monkeypatch):
    g = _field(app, level=1.9)
    ears = _Ears(g, monkeypatch)
    for n in range(1, 6):
        ears.clear()
        g.play_t = n * 45.0
        _pass(g, 0.8)
        assert [p[2] for p in ears.named("ne_letter")] == [sound.LETTER[n - 1]] and ears.names.count("ne_sign") == (n == 5)
        assert math.copysign(1, ears.named("ne_letter")[0][3]) == math.copysign(1, n - 3) or n == 3
    assert list(sound.LETTER) == sorted(sound.LETTER)


def test_a_wave_lights_its_letter_when_it_is_over(app, monkeypatch):
    g = _field(app, [("c", 1000, 300)], level=5, mode="Waves")
    ears = _Ears(g, monkeypatch)
    _pass(g, 0.2)
    assert not ears.named("ne_letter")
    g._kill_enemy(g.enemies[0])
    _pass(g, 1.0)
    assert ears.names.count("ne_letter") == ears.names.count("ne_sign") == 1


def test_what_is_after_you_hums(app, monkeypatch):
    """The nearer and the more of them, the louder, and from where they are."""
    def loud(foes, name):
        g = _field(app, foes)
        ears = _Ears(g, monkeypatch)
        g._read_input = lambda: (0.0, 0.0, None, False, False)
        for _ in range(60):
            g._sounds(1 / 60)
        return ears.loops.get(name, (0.0, 0.0))

    far, near, many = (loud(f, "ne_swarm") for f in ([("c", 1000, 390)], [("c", 740, 390)], [("c", 740, 390 + 20 * i) for i in range(6)]))
    assert loud([], "ne_swarm")[0] == 0.0 < far[0] < near[0] < many[0] <= 0.24 and near[1] > 0.0
    left, close = loud([("h", 200, 390)], "ne_pull"), loud([("h", 560, 390)], "ne_pull")
    assert 0.0 < left[0] < close[0] <= 0.36 and left[1] < 0.0


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    for i, place in enumerate(sound.BEDS):
        g = _field(app, level=1.0 + 5 * i)
        assert g.place() == place
        ears = _Ears(g, monkeypatch)
        g._far_t = 1.0
        state = random.getstate()
        for _ in range(60 * 60):
            g._sounds(1 / 60)
        assert set(ears.names) <= {n for n, _v in sound.FAR[place][0]} and 3 <= len(ears.plays) <= 14, place
        assert all(0.3 < abs(p[3]) < 0.9 for p in ears.plays), "each of them is on one side"
        assert random.getstate() == state, "nobody else's chance is used"


def test_sounds_never_change_the_game(app, monkeypatch):
    """Shots, starters and catches vary by a chance of their own: the enemies' stays theirs."""
    g = _field(app)
    state = random.getstate()
    for _ in range(40):
        g.hear("ne_catch", 0.5, g._vary(), 300)
        g._sounds(1 / 60)
    assert random.getstate() == state


# ---------------------------------------------------------------- the weight of the ship
def _ship(**kw):
    return SimpleNamespace(**{"alive": True, "pvx": 0.0, "pvy": 0.0, "aim": 0.0, **kw})


def test_the_ship_banks_into_a_turn_and_swings_back():
    f, g = motion3d.Flight(), _ship()
    top, seen = 400.0, []
    for i in range(120):
        want = top if i < 60 else 0.0                       # it aims to the right and is pushed downwards, across its way
        g.pvy += (want - g.pvy) * min(1.0, motion3d.STICK / 60)
        f.update(g, 1 / 60)
        seen.append(f.roll)
        if i == 40:
            assert f.push[1] > 0.95 and abs(f.push[0]) < 1e-6
    assert max(seen[:60]) > motion3d.BANK and seen[59] == pytest.approx(motion3d.BANK, abs=0.02), "it swings past where it belongs, and back"
    assert min(seen[60:]) < -0.01 and abs(seen[-1]) < 0.01 and np.abs(seen).max() <= 0.75
    assert math.hypot(*f.push) < 0.05


def test_shots_knock_it_back_by_a_few_centimetres_at_most():
    f, g = motion3d.Flight(), _ship()
    most = 0.0
    for i in range(240):
        if i % 5 == 0:
            f.fired()
        f.update(g, 1 / 60)
        most = max(most, f.back)
        assert 0.0 <= f.back <= motion3d.KICK and 0.0 <= f.flare <= motion3d.FLARE
    assert most > 0.3 * motion3d.KICK
    f.fired(calm=True)
    for _ in range(60):
        f.update(g, 1 / 60, calm=True)
    assert f.back < 1e-4 and f.flare == 0.0


def test_a_hit_rocks_a_tube_and_a_dying_one_flickers():
    glass, e = motion3d.Glass(), SimpleNamespace(kind="s", x=0.0, y=0.0, ang=0.0, hp=3, a=0.0, mini=False)
    assert glass.rock(e) == (0.0, 0.0)
    glass.hit(e, 0.0)
    tips = []
    for _ in range(40):
        glass.update(1 / 60)
        tips.append(glass.rock(e)[0])
    assert 0.1 < max(tips) <= motion3d.ROCK and min(tips) < -0.02 and tips[-1] == 0.0
    burns = [motion3d.dying(e, t) for t in np.arange(0, 3, 1 / 60)]
    e.hp = 1
    dies = [motion3d.dying(e, t) for t in np.arange(0, 3, 1 / 60)]
    assert set(burns) == {1.0} and min(dies) < 0.7 and 0.05 < np.mean(np.array(dies) < 1.0) < 0.4, "it can always be seen"
    glass.broke(e, "s")
    assert len(glass.ghosts) == 1 and not glass.hits
    for _ in range(12):
        glass.update(1 / 60)
    assert not glass.ghosts


def test_a_tube_looks_as_big_as_it_is_when_it_can_hurt():
    size = [motion3d.swollen(t) for t in np.arange(0.0, 2.0, 0.01)]
    assert max(size) <= 1.0 + motion3d.SWELL + 1e-9 and size[-1] == 1.0 and size[0] >= 0.35
    assert all(s >= 1.0 for t, s in zip(np.arange(0.0, 2.0, 0.01), size, strict=True) if t >= 0.33)


# ---------------------------------------------------------------- the yard's current
def test_a_letter_tries_twice_and_burns():
    c = motion3d.Current(2)
    assert c.letters(2, 1 / 60, False) == [] and c.lit == [1, 1, 0, 0, 0]
    assert c.letters(3, 1 / 60, False) == [2]
    seen = []
    for _ in range(90):
        assert c.letters(3, 1 / 60, False) == []
        seen.append(c.lit[2])
    on = np.array(seen) > 0.3
    assert on[0] and np.count_nonzero(np.diff(on.astype(int)) == 1) == 2, "two tries, and then for good"
    assert seen[-1] == 1.0 and c.lit[3:] == [0.0, 0.0]
    calm = motion3d.Current(2)
    slow = [calm.letters(3, 1 / 60, True) and 0.0 or calm.lit[2] for _ in range(60)]
    assert slow == sorted(slow) and slow[-1] == 1.0, "without a flicker"


def test_whatever_takes_a_lot_of_current_makes_the_lights_sag():
    for what, (depth, life) in motion3d.SAGS.items():
        c = motion3d.Current(5)
        assert c.left(1 / 60, False) == 1.0
        c.took_by(what)
        left = [c.left(1 / 60, False) for _ in range(90)]
        assert min(left) == pytest.approx(1.0 - depth, abs=0.03) and left[-1] == 1.0 and left[int(life * 60) + 1] == 1.0
        c.took_by(what)
        assert {c.left(1 / 60, True) for _ in range(90)} == {1.0}, "not with reduced motion"


def test_the_lamps_come_on_from_left_to_right_and_then_the_frame():
    first = {}
    for t in np.arange(0.0, 1.0, 1 / 120):
        for i, k in enumerate(motion3d.Current.lamps(0.5, t, False)):
            assert 0.0 <= k <= 1.0
            if k > 0.6:
                first.setdefault(i, t)
    order = sorted(first, key=first.get)
    assert order[-1] == 4 and [yard3d.LAMPS[i][0] for i in order[:4]] == sorted(p[0] for p in yard3d.LAMPS)
    assert motion3d.Current.lamps(0.4, 0.1, True) == [0.4] * 5 and motion3d.Current.lamps(1.0, None, False) == [1.0] * 5


@pytest.mark.parametrize("calm", [False, True])
def test_the_switch_is_heard_and_felt_when_the_lights_go(engine, monkeypatch, calm):  # noqa: F811
    g = _open(engine, level=5.99, foes=[("s", 200, 200)], calm=calm)
    v = g.view
    ears = _Ears(g, monkeypatch)
    g._far_t = 1e9
    g.invuln = 1e9
    dark = []
    travel = v.travel

    def watched(dt):
        power = travel(dt)
        dark.append((power, tuple(ears.names), v.here))
        return power

    v.travel = watched
    _until(engine, lambda: v.here == "diner" and v.move is None, dt=1 / 30)
    assert [n for n in ears.names if n in ("ne_off", "ne_on")] == ["ne_off", "ne_on"]
    before = [p for p, names, _h in dark if "ne_off" not in names]
    between = [p for p, names, _h in dark if "ne_off" in names and "ne_on" not in names]
    assert set(before) == {1.0} and min(between) < 0.03 and 4 <= len(between) <= 30
    assert all(ng.RUMBLE[k][:3] in ears.rumbles for k in ("off", "on"))
    assert v.feeds == [1.0] * 5 and v.sagged == 1.0


def test_a_bomb_dims_the_yard_and_not_the_enemies(engine):  # noqa: F811
    g = _open(engine, level=3, foes=[("s", 100, 640)])
    g.bombs = 1
    g._bomb()
    least = 1.0
    for _ in range(60):
        engine.step(1, 1 / 60)
        least = min(least, *g.view.feeds)
    assert least < 0.4 and g.view.feeds == [1.0] * 5
    g = _open(engine, level=3, foes=[("s", 100, 640)], calm=True)
    g._bomb()
    for _ in range(30):
        engine.step(1, 1 / 60)
        assert g.view.feeds == [1.0] * 5


# ---------------------------------------------------------------- who lives there
class _Quiet:
    """Counts what would be drawn, and where."""

    def __init__(self):
        self.calls = {}

    def draw(self, data, _mat, m=None, tint=None):
        self.calls.setdefault(id(data), []).append(np.asarray(m, float).reshape(1, 4, 4))

    def draw_instanced(self, data, _mat, mats, tints=None):
        self.calls.setdefault(id(data), []).append(np.asarray(mats, float))
        assert tints is None or len(tints) == len(mats)

    def of(self, data):
        got = self.calls.get(id(data))
        return np.concatenate(got)[:, :3, 3] if got else np.zeros((0, 3))


class _Ground(list):
    def add(self, at, colour, _reach):
        self.append((np.asarray(at, float), np.broadcast_to(np.asarray(colour, float), (len(at), 3))))


BITS = SimpleNamespace(line=object(), glow=object(), puff=object())


@pytest.fixture(scope="module")
def folk():
    return life3d.Folk(None)


def _seen(life, folk, key):
    rec, ground = _Quiet(), _Ground()
    life.draw(rec, folk, BITS, ground, art3d.LOOKS[key])
    return rec, ground


def _who(life, folk, key, name):
    """Where whoever makes that sound is (x and z), if they are there."""
    rec, ground = _seen(life, folk, key)
    if name == "ne_buzz":
        i, k = life.bad
        return np.array([yard3d.SPOTS[i]]) if k > 0 else np.zeros((0, 2))
    if name == "ne_train":
        return np.array([at[[0, 2]] for ats, light in ground for at, c in zip(ats, light, strict=True) if c.max() > 0.05]).reshape(-1, 2)
    data = {"ne_drip": BITS.line, "ne_steam": BITS.puff, "ne_can": folk.tin, "ne_cat": folk.cat, "ne_ball": folk.ball, "ne_coin": folk.coin, "ne_cards": folk.card}[name]
    return rec.of(data)[:, [0, 2]]


@pytest.mark.parametrize("key", sound.BEDS)
def test_whoever_is_heard_is_seen_on_that_side_and_leaves_again(folk, key):
    cam = art3d.camera(16 / 9)
    frame = cam.projection(16 / 9) @ cam.view()
    for name, _volume in sound.FAR[key][0]:
        for n in range(8):
            side = 1 if n % 2 else -1
            life = life3d.Life(n)
            life.update(1 / 60, key)
            life.owed = 1e9                                 # (no rain but the drop that is heard)
            life.heard(name, 0.6 * side)
            shown = 0
            for _ in range(60 * 14):
                life.update(1 / 60, key)
                life.owed = 1e9
                at = _who(life, folk, key, name)
                if name == "ne_can":
                    at = at[at[:, 0] * side > 0]
                if name not in ("ne_cards", "ne_cat", "ne_ball"):
                    assert (at[:, 0] * side > 0).all(), (name, "where it is heard, it is seen")
                for x, z in at[:4]:
                    q = frame @ (x, yard3d.FLOOR, z, 1.0)
                    shown += abs(q[0]) < q[3] and abs(q[1]) < q[3]
            assert shown > 25, (name, "nobody can see it")
            left = _who(life, folk, key, name)
            assert name in ("ne_can", "ne_coin") or not len(left), (name, "it is still there")


@pytest.mark.parametrize("key", sound.BEDS)
def test_nobody_gets_in_the_way(folk, key):
    """They keep to the strip behind the net, or lie on the ground far below it."""
    life, hand = life3d.Life(3), random.Random(2)
    for i in range(60 * 40):
        if i % 50 == 0:
            life.heard(hand.choice(sound.FAR[key][0])[0], hand.choice((-0.6, 0.6)))
        life.update(1 / 60, key)
        if i % 9:
            continue
        rec, _ground = _seen(life, folk, key)
        assert sum(len(c) for c in rec.calls.values()) < 40
        for data, mats in rec.calls.items():
            at = np.concatenate(mats)
            assert np.isfinite(at).all()
            if data == id(BITS.line):
                assert np.allclose(at[:, 1, 3], yard3d.FLOOR, atol=0.02), "a ring lies in its puddle"
            else:
                assert at[:, 2, 3].max() < -7.6, "nobody comes under the net"
    assert len(life.rings) < 16 and len(life.coins) <= 6


def test_life_has_a_chance_of_its_own_and_keeps_still_when_asked(folk):
    state = random.getstate(), np.random.get_state()[1].tolist()
    for key in sound.BEDS:
        life = life3d.Life(2)
        life.update(1 / 60, key)
        for name, _v in sound.FAR[key][0]:
            life.heard(name, 0.5)
        for _ in range(30):
            life.update(1 / 60, key)
        life.update(1 / 60, key, calm=True)
        still = [np.concatenate(m) for m in _seen(life, folk, key)[0].calls.values()]
        assert life.bad == (-1, 0.0) and life.cat is None and not life.rings
        for _ in range(30):
            life.update(1 / 60, key, calm=True)
        after = [np.concatenate(m) for m in _seen(life, folk, key)[0].calls.values()]
        assert all(np.allclose(a, b) for a, b in zip(still, after, strict=True))
        none = life3d.Life(2, 0.0)                          # Particles 0: no rain, moths, steam or cards, but who is heard still comes
        for _ in range(120):
            none.update(1 / 60, key)
        none.heard("ne_cards", 0.5)
        none.heard("ne_steam", 0.5)
        none.update(1 / 60, key)
        rec, _g = _seen(none, folk, key)
        assert not len(rec.of(folk.moth)) and not len(rec.of(folk.card)) and not len(rec.of(BITS.puff)) and not len(rec.of(BITS.line))
        none.heard("ne_cat", 0.5)
        none.update(1 / 60, key)
        assert len(_seen(none, folk, key)[0].of(folk.cat)) == 1
    assert (random.getstate(), np.random.get_state()[1].tolist()) == state


def test_the_cat_looks_at_you_and_makes_off_when_there_is_a_bang():
    looked, times = [], []
    for bang in (False, True):
        life = life3d.Life(4)
        life.update(1 / 60, "diner")
        life.heard("ne_cat", -0.6)
        most, t = 0.0, 0.0
        while life.cat is not None:
            assert life.cat["x"] < 0.0
            most, t = max(most, life.cat["turned"]), t + 1 / 60
            if bang and t > 2.0:
                life.fright()
            life.update(1 / 60, "diner")
            assert t < 20.0
        looked.append(most)
        times.append(t)
    assert looked == [1.0, 0.0] and times[1] < times[0] - 3.0


def test_the_ball_gets_to_the_pins_when_the_crash_is_heard_and_somebody_sets_them_up():
    life = life3d.Life(1)
    life.update(1 / 60, "lanes")
    up = np.stack(life.pins()[0])
    life.heard("ne_ball", 0.6)
    stood = []
    for _ in range(int(60 * 12)):
        life.update(1 / 60, "lanes")
        stood.append(sum(m[1, 1] > 0.99 for m in life.pins()[0]))
    fell = np.argmax(np.array(stood) < 10) / 60
    assert abs(fell - life3d.ROLL) < 0.06 and min(stood) == 0 and stood[-1] == 10
    assert np.allclose(np.stack(life.pins()[0])[:, :, [1, 3]], up[:, :, [1, 3]]), "(each of them may have been turned round itself)"


def test_a_new_quarter_has_none_of_the_old_ones_visitors(folk):
    life = life3d.Life(1)
    life.update(1 / 60, "diner")
    life.heard("ne_cat", 0.6)
    life.heard("ne_steam", 0.6)
    for _ in range(40):
        life.update(1 / 60, "diner")
    assert life.cat is not None and len(life.steam.alive)
    life.update(1 / 60, "lanes")
    assert life.cat is None and not len(life.steam.alive) and life.vent is None


def test_the_view_shows_who_the_game_hears(engine):  # noqa: F811
    g = _open(engine, level=7, foes=[("s", 100, 640)])
    g._tell("heard", what="ne_cat", pan=-0.6)
    engine.step(1, 1 / 60)
    assert g.view.life.cat["side"] == -1
    g = _open(engine, level=7, foes=[("s", 100, 640)], calm=True)
    g._tell("heard", what="ne_cat", pan=-0.6)
    engine.step(1, 1 / 60)
    assert g.view.life.cat is None


# ---------------------------------------------------------------- what it leaves behind
def test_embers_follow_the_flame_and_only_the_flame():
    fx = effects3d.Effects(1, 1.0)
    for _ in range(60):
        fx.wake(640, 390, (0.0, 0.0), 1 / 60)
    assert not len(fx.sparks.alive)
    for _ in range(12):
        fx.wake(640, 390, (1.0, 0.0), 1 / 60)
    way = fx.sparks.vel[fx.sparks.alive]
    assert 5 < len(way) < 16 and way[:, 0].mean() < -0.5, "away from where it is pushed"
    none = effects3d.Effects(1, 0.0)
    for _ in range(30):
        none.wake(640, 390, (1.0, 0.0), 1 / 60)
    none.empty(640, 390)
    none.catch([(0.0, 1.0, 0.0)] * 12, (255, 80, 80))
    assert not len(none.sparks.alive) and none.rings, "Particles 0: no sparks, but what tells you something stays"


def test_broken_glass_lies_there_for_a_while_and_never_piles_up():
    fx = effects3d.Effects(1, 1.0)
    e = SimpleNamespace(kind="s", x=500.0, y=300.0, r=19.0)
    for _ in range(60 * 8):
        fx.kill(e, "s")
        fx.update(1 / 60)
        assert len(fx.glass.alive) <= effects3d.LYING
    for _ in range(100):
        fx.update(1 / 60)
    lying = fx.glass.pos[fx.glass.alive]
    assert len(lying) > 50 and np.quantile(lying[:, 1], 0.9) < yard3d.FLOOR + 0.1, "it is on the ground by now"
    for _ in range(60 * 6):
        fx.update(1 / 60)
    assert not len(fx.glass.alive)
