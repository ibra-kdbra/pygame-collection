"""Ember Depths' feel: every sound is there and clean; a blow is seen, heard, felt and read of when it lands and not before; nobody
is heard whom the rules keep from you; what hangs swings and what is hit gives way, but the run never changes for it; and whoever
else lives down there is only where you can see the floor, and keeps still when asked."""

import math
import random
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.games.base import by_id
from arcadium.games.depths import art3d, beats, cast3d, data, dungeon, effects3d, life3d, motion3d, sound
from arcadium.games.depths import game as dg
from arcadium.games.depths.world import FloorItem, World

from .test_ember_depths_3d import Delver, _foe, _open, _own_chance, _room, _state, engine  # noqa: F401 - the engine window, once for these tests too

ASSETS = Path(dg.__file__).parents[2] / "assets" / "audio"
REALM_AT = {"undercroft": 1, "hollow": 4, "sunken": 7, "ember": 9}
FRAME = 1 / 60


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    assert set(sound.loops()) == {sound.air(p) for p in sound.BEDS} | set(sound.HELD)
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.6 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    assert set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(sound.STEPS) == set(life3d.VISITS) == set(REALM_AT)
    asked = {name for what, _least, _most in sound.FAR.values() for name, _v in what} | set(sound.SOON) | set(life3d.NOISE.values())
    asked |= {*sound.STEPS.values(), *filter(None, sound.WORN), *sound.VOICES.values(), *sound.FLESH.values(), *sound.FINDS.values(), *sound.DRINKS.values()}
    asked |= {f[0] for f in sound.FEET.values()} | {n for b in sound.BLADES for n in b[:2]}
    for f in ("game.py", "view3d.py"):
        asked |= set(re.findall(r'"(ed_[a-z_0-9]+)"', (Path(dg.__file__).parent / f).read_text()))
    assert asked == set(sound.SHOTS) | set(sound.HELD)
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 6.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


def test_everybody_and_everything_has_a_sound_of_its_own():
    assert set(sound.VOICES) == set(sound.FLESH) == set(data.MONSTERS) and len(set(sound.VOICES.values())) == len(sound.VOICES)
    assert set(sound.FEET) == set(data.MONSTERS) - {"wraith"}, "a Pale Wraith makes none"
    assert len(sound.BLADES) == len(data.WEAPONS) and len(sound.WORN) == len(data.ARMOURS)
    assert set(sound.DRINKS) == set(data.POTIONS)


def test_every_recording_belongs_to_a_sound():
    """A file nobody asks for would never be heard, and its sound would stay a synthesized one."""
    takes = {f.name.split(".")[0] for f in (ASSETS / "sfx").glob("ed_*.ogg")}
    assert takes <= set(sound.SHOTS) and set(sound.SOON) <= takes
    assert {f.stem for f in (ASSETS / "loops").glob("ed_*.ogg")} <= set(sound.loops())


def test_a_blow_speaks_the_moment_it_lands():
    """A recording that takes its time to begin would be heard after what it belongs to."""
    import pygame

    if not pygame.mixer.get_init():
        pygame.mixer.init(44100, -16, 2, 512)
    rate = pygame.mixer.get_init()[0]
    for name in {b[1] for b in sound.BLADES} | set(sound.FLESH.values()) | set(sound.STEPS.values()) | {"ed_hurt", "ed_crit", "ed_bump", "ed_blast", "ed_bolt_hit"}:
        for f in (ASSETS / "sfx").glob(f"{name}.*.ogg"):
            x = np.abs(pygame.sndarray.array(pygame.mixer.Sound(str(f))).astype(float)).reshape(-1, pygame.mixer.get_init()[2]).max(axis=1)
            assert np.nonzero(x > 0.35 * x.max())[0][0] / rate < 0.042, f.name


def test_the_gamepad_can_do_what_it_is_asked():
    for kind, (low, high, ms, weight) in dg.RUMBLE.items():
        assert 0.0 <= low <= 1.0 and 0.0 <= high <= 1.0 and max(low, high) > 0.1 and 40 <= ms <= 700 and weight >= 0, kind
    src = Path(dg.__file__).read_text()
    asked = {k for call in re.findall(r"self\.feel\(([^\n]*)", src) for k in re.findall(r'"(\w+)"', call.split(" == ")[0])} | {"hit", "find"}
    assert asked - {"crit", "oil"} <= set(dg.RUMBLE) and set(dg.RUMBLE) <= set(re.findall(r'"(\w+)"', src))


# ---------------------------------------------------------------- when things happen
def _beat(events, px=5, py=5):
    return [(at, e[0]) for at, e, _by in beats.beats(events, px, py)]


def _somebody(kind="grunt", x=6, y=5, **more):
    m = SimpleNamespace(kind=kind, x=x, y=y, rx=float(x), ry=float(y), alive=True, uid=1)
    for k, v in more.items():
        setattr(m, k, v)
    return m


def test_a_blow_takes_a_moment_to_arrive_and_the_answer_comes_after_it():
    m = _somebody()
    got = _beat([("bump", "player", 6, 5), ("hit", 6, 5, 4, "hit", "grunt", m), ("bump", m, 5, 5), ("hurt", 5, 5, 3)])
    assert [k for _at, k in got] == ["bump", "hit", "bump", "hurt"]
    swing, hit, back, hurt = [at for at, _k in got]
    assert swing == 0.0 and hit == pytest.approx(beats.BLOW) and hit < back < hurt and hurt == pytest.approx(back + beats.BLOW)


def test_who_dies_does_so_when_the_blow_lands():
    m = _somebody()
    got = dict((k, at) for at, k in _beat([("bump", "player", 6, 5), ("hit", 6, 5, 9, "hit", "grunt", m), ("death", m)]))
    assert got["death"] == got["hit"] == pytest.approx(beats.BLOW)


@pytest.mark.parametrize("far", [2, 5, 7])
def test_a_shot_hurts_when_it_has_flown_there(far):
    m = _somebody("caster", 5 + far, 5)
    bolt, hurt = [at for at, _k in _beat([("bolt", m.x, m.y, 5, 5, (150, 160, 255)), ("hurt", 5, 5, 4)])]
    assert hurt - bolt == pytest.approx(beats.flight(m.x, m.y, 5, 5)) and 0.1 < hurt - bolt < 0.3


def test_many_of_them_strike_one_after_another_but_never_for_long():
    crowd = [_somebody(uid=i) for i in range(8)]
    got = _beat([e for m in crowd for e in (("bump", m, 5, 5), ("hurt", 5, 5, 1))])
    hurts = [at for at, k in got if k == "hurt"]
    assert hurts == sorted(hurts) and len(set(hurts)) > 4 and hurts[1] - hurts[0] == pytest.approx(beats.APART)
    assert max(hurts) <= beats.LAST + beats.BLOW + 1e-9, "you are never made to wait for it"


def test_what_the_rules_tell_is_told_in_that_order_and_nothing_is_lost(engine):  # noqa: F811
    """Whatever a real run brings: every event has a moment, and what follows from another never comes before it."""
    told = []
    for seed, depth in ((3, 2), (5, 5), (7, 8), (9, 10)):
        g = _open(engine, depth, seed=seed)
        w, play, events = g.w, Delver(g, curious=99), g._events

        def listen(prev, w=w, events=events):
            before = list(w.events)
            out = beats.beats(before, w.px, w.py)
            told.append(out)
            assert [e for _at, e, _by in out] == before and all(0.0 <= at < 0.9 for at, _e, _by in out)
            for (at, e, _b), (late, then, _c) in zip(out, out[1:], strict=False):
                if e[0] == "hit" and then[0] == "death" or then[0] == "hurt" and e[0] in ("bump", "bolt", "drain"):
                    assert late >= at, (e, then)
            events(prev)

        g._events = listen
        for _ in range(110):
            play()
            engine.step(1)
    kinds = {e[0] for out in told for _at, e, _by in out}
    assert {"step", "bump", "hit", "death", "hurt"} <= kinds


# ---------------------------------------------------------------- what is heard, felt and shown
class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.g = g
        self.loops, self.plays, self.rumbles, self.most = {}, [], [], 0
        monkeypatch.setattr(g.app.audio, "loop", self._loop)
        monkeypatch.setattr(g.app.audio, "play", self._play)
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def _loop(self, key, _make, volume, pan=0.0):
        assert 0.0 < volume <= 1.0 and -1.0 <= pan <= 1.0, key
        self.loops[key] = (volume, pan)
        self.most = max(self.most, len(self.loops))

    def _play(self, name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0):
        if name.startswith("ed_"):                                           # (menus, trophies and your heart have sounds of their own)
            assert 0.0 < volume <= 1.0 and 0.4 < pitch < 2.6 and -1.0 <= pan <= 1.0, (name, volume, pitch, pan)
        self.plays.append((name, volume, pitch, pan))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]

    @property
    def names(self):
        return [p[0] for p in self.plays]

    def clear(self):
        self.loops, self.plays, self.rumbles = {}, [], []


def _hall(app, depth=1, seed=11):
    """A run in the classic window, in the middle of a large room with nobody and nothing about."""
    app.settings["reduced_motion"] = False
    app.storage.game("depths")["seen_help"] = True
    app.launch(by_id("depths"), "Normal")
    g = app.current_game
    w = g.w = World(seed)
    while w.depth < depth:
        w.descend_to(w.depth + 1)
    w.mons, w.mon_at, w.items = [], {}, {}
    w.events.clear()
    g.view = SimpleNamespace(at=[0, 0], stood=(0, 0))
    _room(g)
    g.view = None
    g._been, g._warned = {}, w._low_oil_warned
    g._far_t = g._snore_t = 1e9                             # nothing far off, unless it is what the test is about
    g._soon, g.beats, g._news = [], [], []
    g.hp_seen = w.hp
    return g


def _pass(g, seconds):
    for _ in range(round(seconds / FRAME)):
        g.update(FRAME)


def _hurt_in(g, seconds, step=FRAME):
    """When the health you see goes down within that time, or None."""
    was = g.health()
    for i in range(round(seconds / step)):
        g.update(step)
        if g.health() < was:
            return (i + 1) * step
    return None


@pytest.mark.parametrize("realm", list(REALM_AT))
def test_your_steps_sound_like_the_floor_and_what_you_wear(app, monkeypatch, realm):
    for tier in (0, len(data.ARMOURS) - 1):
        g = _hall(app, REALM_AT[realm])
        assert g.realm == realm
        g.w.armour = {**g.w.armour, "tier": tier}
        ears = _Ears(g, monkeypatch)
        g._act("move", 1, 0)
        _pass(g, 0.1)
        assert ears.names.count(sound.STEPS[realm]) == 1 and (sound.WORN[tier] in ears.names) == (tier > 0)
        assert sound.air(realm) in ears.loops


def test_a_wall_is_felt_and_costs_no_turn(app, monkeypatch):
    g = _hall(app)
    w = g.w
    w.px = min(x for x, y in w.visible if y == w.py and all(w.floor.walkable(a, w.py) for a in range(x, w.px)))
    w.refresh_vision()
    ears, turn = _Ears(g, monkeypatch), w.turn
    assert not w.floor.walkable(w.px - 1, w.py)
    g._act("move", -1, 0)
    assert ears.names == ["ed_bump"] and ears.rumbles == [dg.RUMBLE["bump"][:3]] and w.turn == turn


@pytest.mark.parametrize("kind", [k for k in data.MONSTERS if k not in ("mimic", "wraith")])
def test_everybody_sounds_like_what_they_are_made_of(app, monkeypatch, kind):
    g = _hall(app)
    m = _foe(g, kind, 1, 0)
    m.hp = m.max_hp = 500
    for tier in (0, 4):
        g.w.weapon = {**g.w.weapon, "tier": tier}
        g.w.rng.seed(3)
        ears = _Ears(g, monkeypatch)
        g._act("move", 1, 0)
        assert ears.names[0] == sound.BLADES[tier][0] and sound.FLESH[kind] not in ears.names, "first the swing"
        _pass(g, beats.BLOW + FRAME)
        if m.alive and ears.named(sound.FLESH[kind]):
            assert ears.named(sound.BLADES[tier][1]) and ears.named(sound.FLESH[kind])[0][3] > 0.0, "on the right, where they stand"
            assert ears.rumbles[-1] in (dg.RUMBLE["hit"][:3], dg.RUMBLE["crit"][:3]) or len(ears.rumbles) > 1
        _pass(g, 1.0)
        g.w.hp = g.w.max_hp
        m.x, m.y = g.w.px + 1, g.w.py
        g.w.mon_at = {(m.x, m.y): m}
        m.fuse = 0


def test_a_shot_is_read_and_felt_when_it_lands_and_not_before(app, monkeypatch):
    g = _hall(app)
    w = g.w
    ears, full, said = _Ears(g, monkeypatch), w.hp, len(w.log)
    x0 = w.px + 4
    w.events.append(("bolt", x0, w.py, w.px, w.py, (150, 160, 255)))
    w._hurt_player(5, "Glim Mage", armour=False)
    w.say("The Glim Mage's bolt hits you for 5.")
    g._events((w.px, w.py))
    assert w.hp == full - 5 and g.health() == full and "bolt" not in "".join(t for t, *_ in g.told[0]) and len(w.log) > said
    assert "ed_bolt" in ears.names and "ed_hurt" not in ears.names and not ears.rumbles
    life = beats.flight(x0, w.py, w.px, w.py)
    at = _hurt_in(g, 1.0)
    assert life - FRAME <= at <= life + 2 * FRAME and g.health() == full - 5 and "bolt" in g.told[0][-1][0]
    assert {"ed_bolt_hit", "ed_hurt"} <= set(ears.names) and len(ears.rumbles) == 1


def test_whoever_is_dead_stands_until_the_blow_lands(app, monkeypatch):
    g = _hall(app)
    w = g.w
    m = _foe(g, "grunt", 1, 0, hp=1)
    ears = _Ears(g, monkeypatch)
    score, kills = g.told[1:]
    while m.alive:
        g._act("move", 1, 0)
    assert g.doomed == [m] and g.health(m) > 0 and g.told[1:] == (score, kills) and w.kills == kills + 1 and "ed_gone" not in ears.names
    app.step(1)                                                              # (and it is drawn)
    _pass(g, beats.BLOW)
    assert not g.doomed and g.health(m) == 0 and g.told[1] == g.score == score + 50 and g.told[2] == kills + 1 and "ed_gone" in ears.names


def test_a_deadly_blow_empties_the_bar_and_only_that(app):
    """More hurt than there was health left, and healing: the bar never goes the wrong way."""
    g = _hall(app)
    w = g.w
    w.hp = g.hp_seen = 7
    w.events.append(("bump", _foe(g, "brute", 1, 0), w.px, w.py))
    w._hurt_player(30, "Moss Brute", armour=False)
    g._events((w.px, w.py))
    seen = [g.health()]
    for _ in range(12):
        g.update(FRAME)
        seen.append(g.health())
    assert seen[0] == 7 and seen[-1] == 0 and sorted(seen, reverse=True) == seen


def test_playing_on_at_once_never_leaves_the_picture_behind(app):
    """Whoever holds a key down strikes again before the last blow's news has been read: it still comes, in order, and catches up."""
    g = _hall(app)
    m = _foe(g, "brute", 1, 0)
    m.hp = m.max_hp = 9000
    shown, turns = [], []
    for _ in range(40):
        g.w.hp = g.w.max_hp
        g._act("move", 1, 0)
        for _ in range(3):
            g.update(FRAME)
            shown.append(g.health(m))
        turns.append(len(g._news))
    assert sorted(shown, reverse=True) == shown and max(turns) <= 14 and g.health(m) - m.hp < 120
    _pass(g, 1.0)
    assert g.health(m) == m.hp and not g._news and not g.beats and g.told == g._now()


def test_nobody_is_heard_whom_you_could_not_see(app, monkeypatch):
    """Through whole floors: feet, voices and fuses belong to somebody visible, and somebody who wakes out of sight only stirs."""
    feet, voices = {f[0] for f in sound.FEET.values()}, set(sound.VOICES.values())
    heard = 0
    for seed, depth in ((21, 2), (22, 4), (23, 7), (24, 9)):
        app.launch(by_id("depths"), "Normal")
        g = app.current_game
        w = g.w = World(seed)
        while w.depth < depth:
            w.descend_to(w.depth + 1)
        w.events.clear()
        g._been, g._soon, g.beats = {}, [], []
        ears, play = _Ears(g, monkeypatch), Delver(g, curious=99)
        for _ in range(90):
            ears.clear()
            before = {m.uid for m in w.mons if m.alive and w.monster_visible(m)}
            play()
            about = [m for m in w.mons if w.monster_visible(m) or m.uid in before]
            now = {n for n, *_ in ears.plays} | {n for _t, n, *_ in g._soon}
            assert not now & feet or any(m.kind in sound.FEET and sound.FEET[m.kind][0] in now for m in about)
            for kind, voice in sound.VOICES.items():
                assert voice not in now or kind == "mimic" or any(m.kind == kind for m in about) or kind == "summoner", (kind, depth)
            heard += len(now & (feet | voices))
            g.beats, g._soon = [], []
    assert heard > 40


def test_somebody_who_wakes_in_the_dark_only_stirs(app, monkeypatch):
    g = _hall(app)
    w = g.w
    x, y = next((x, y) for y in range(dungeon.H) for x in range(dungeon.W) if w.floor.walkable(x, y) and (x, y) not in w.visible and math.dist((x, y), (w.px, w.py)) > 12)
    for spot, name in (((x, y), "ed_stir"), ((w.px + 2, w.py), sound.VOICES["brute"])):
        ears = _Ears(g, monkeypatch)
        m = w.spawn_mon("brute", *spot, awake=True)
        w.events.append(("alert", m))
        g._events((w.px, w.py))
        assert [n for n in ears.names if n in ("ed_stir", *sound.VOICES.values())] == [name]
        w.events.clear()


def test_never_more_than_six_loops_at_once(app, monkeypatch):
    """The worst there is: from one realm into the next as the oil runs low, with a keg hissing and a boss in sight."""
    for depth in (4, 9):
        g = _hall(app, depth)
        boss = _foe(g, "boss1" if depth == 4 else "boss2", 3, 0)
        keg = _foe(g, "bloat", -2, 0, fuse=2)
        ears = _Ears(g, monkeypatch)
        _pass(g, 1.5)
        g.w.depth += 2
        for oil in (50.0, 10.0, 0.0):
            g.w.oil = oil
            for _ in range(60):
                ears.loops = {}
                g.update(FRAME)
        assert boss.alive and keg.alive and 4 <= ears.most <= 6


def test_the_flame_gutters_and_then_the_dark_is_heard(app, monkeypatch):
    g = _hall(app)
    ears = _Ears(g, monkeypatch)
    for oil, there, gone in ((90.0, "ed_burn", "ed_gutter"), (10.0, "ed_gutter", "ed_burn"), (0.0, "ed_dark", "ed_gutter")):
        g.w.oil = oil
        _pass(g, 2.0)
        ears.loops = {}
        g.update(FRAME)
        assert there in ears.loops and gone not in ears.loops, oil


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    for realm, depth in REALM_AT.items():
        g = _hall(app, depth)
        ears, own = _Ears(g, monkeypatch), g.w.rng.getstate()
        random.seed(5)
        want = random.random()
        random.seed(5)
        g._far_t = 0.0
        _pass(g, 60.0)
        what, least, most = sound.FAR[realm]
        far = [n for n in ears.names if n in {n for n, _v in what}]
        assert 60 / most - 1 <= len(far) <= 60 / least + 1 and random.random() == want and g.w.rng.getstate() == own


def test_a_small_thing_never_cuts_a_big_one_short(app, monkeypatch):
    g = _hall(app)
    ears = _Ears(g, monkeypatch)
    g.feel("blast")
    g.feel("hit")
    assert ears.rumbles == [dg.RUMBLE["blast"][:3]]
    g.feel("dead")
    assert ears.rumbles[-1] == dg.RUMBLE["dead"][:3]
    _pass(g, dg.RUMBLE["dead"][2] / 1000 + 0.05)
    g.feel("hit", 0.5)
    low, high, ms, _w = dg.RUMBLE["hit"]
    assert ears.rumbles[-1] == (low * 0.5, high * 0.5, ms)


def test_your_heart_is_heard_after_the_blow_that_made_it_race(app, monkeypatch):
    g = _hall(app)
    w = g.w
    w.hp = g.hp_seen = 12
    ears = _Ears(g, monkeypatch)
    w.events.append(("bump", _foe(g, "grunt", 1, 0), w.px, w.py))
    w._hurt_player(8, "Gloomling", armour=False)
    g._events((w.px, w.py))
    _pass(g, 1.0)
    assert ears.names.index("ed_hurt") < ears.names.index("heartbeat") and ears.names.count("heartbeat") == 1


def test_nothing_follows_you_down_the_stairs(app, monkeypatch):
    g = _hall(app)
    w = g.w
    g.beats = [[0.2, ("tread", _foe(g, "brute", 2, 0)), None]]
    g._news, g.bolts = [[0.3, g._now()]], [[1, 1, 2, 2, (1, 2, 3), 0.2, 0.2]]
    ears = _Ears(g, monkeypatch)
    w.descend_to(2)
    g._events((w.px, w.py))
    assert not g.bolts and not g.doomed and not g._news and not [b for b in g.beats if b[1][0] == "tread"]
    _pass(g, 1.0)
    assert "ed_down" in ears.names and "ed_arrive" in ears.names and dg.RUMBLE["stairs"][:3] in ears.rumbles


def test_a_charge_is_run_and_not_jumped(app):
    g = _hall(app, 5)
    m = _foe(g, "boss1", 1, 0)
    m.rx = float(m.x + 6)
    seen = [m.rx]
    while abs(m.rx - m.x) > 0.05 and len(seen) < 60:
        g.update(FRAME)
        seen.append(m.rx)
    assert 5 / dg.RUSH < len(seen) * FRAME < 0.6 and max(a - b for a, b in zip(seen, seen[1:], strict=False)) <= dg.RUSH * FRAME + 1e-6


# ---------------------------------------------------------------- the run is the same, whatever is heard and shown
def test_sounds_and_beats_never_change_the_run(app, monkeypatch):
    """The same hand once with everything, and once with nothing to be heard and all of it at once."""
    runs = []
    for quiet in (False, True):
        _own_chance(monkeypatch)
        app.launch(by_id("depths"), "Normal")
        g = app.current_game
        if quiet:
            monkeypatch.setattr(g, "hear", lambda *_a, **_k: None)
            monkeypatch.setattr(g, "_feet", lambda: None)
            monkeypatch.setattr(dg, "beats", lambda events, _x, _y: [(0.0, e, None) for e in events])
        play, states = Delver(g, curious=99), []
        for i in range(160):
            play()
            app.step(1 + (i % 7 == 0) * 9)
            states.append(_state(g))
        runs.append(states)
        monkeypatch.undo()
    assert runs[0] == runs[1]


# ---------------------------------------------------------------- the lantern, what gives way, and the eye
def _walk(lamp, seconds, speed, dt=FRAME, at=0.0):
    out = []
    for _ in range(round(seconds / dt)):
        at += speed * dt
        lamp.update(dt, (at, 2.0, 0.0))
        out.append(float(lamp.swing[0]))
    return out, at


def test_the_lantern_stays_behind_swings_through_and_comes_to_rest():
    lamp = motion3d.Lantern()
    lamp.update(FRAME, (0.0, 2.0, 0.0))
    off, at = _walk(lamp, 0.4, 6.0)
    assert min(off[:12]) < -0.15, "it hangs back as you set off"
    stop, _at = _walk(lamp, 1.0, 0.0, at=at)
    assert max(stop) > 0.15, "and swings on when you stop"
    rest, _at = _walk(lamp, 8.0, 0.0, at=at)
    assert abs(rest[-1]) < 0.01 and max(map(abs, off + stop + rest)) <= motion3d.LIMIT + 1e-9


def test_the_lantern_swings_alike_at_any_frame_rate():
    ends = []
    for dt in (1 / 30, 1 / 60, 1 / 144):
        lamp = motion3d.Lantern()
        lamp.update(dt, (0.0, 2.0, 0.0))
        lamp.jolt(2.0, 0.0)
        most = max(abs(x) for x in _walk(lamp, 0.5, 0.0, dt)[0])
        ends.append(most)
    assert max(ends) - min(ends) < 0.04, ends


def test_the_lantern_knows_where_it_is_and_creaks_now_and_then():
    lamp = motion3d.Lantern()
    lamp.update(FRAME, (0.0, 2.0, 0.0))
    lamp.update(FRAME, (30.0, 2.0, 12.0))                                    # a scroll has put you elsewhere
    assert not lamp.speed.any()
    lamp.jolt(4.0, 0.0)
    creaks = 0
    for _ in range(180):
        lamp.update(FRAME, (30.0, 2.0, 12.0))
        creaks += lamp.creak > 0
        assert 0.0 <= lamp.creak <= 1.0
    assert 1 <= creaks <= 3
    lamp.swing[:] = 0.3, 0.0
    ahead, aside = lamp.hang(math.pi / 2)                                    # looking along +x, that is straight ahead
    assert ahead == pytest.approx(0.3) and aside == pytest.approx(0.0, abs=1e-9)


def test_a_body_gives_way_and_is_back_in_its_place():
    give = motion3d.Give()
    give.push(3.0, 4.0, 5.0)
    give.press(2.6)
    far = low = 0.0
    for _ in range(90):
        give.update(FRAME)
        far, low = max(far, math.hypot(give.x, give.z)), max(low, give.down)
        wide, high = give.shape()
        assert 0.8 < wide < 1.2 and 0.64 < high < 1.36
        if give.x or give.z:
            assert abs(give.z * 3.0 - give.x * 4.0) < 1e-6, "along the way it was pushed"
    assert 0.1 < far < 0.45 and 0.05 < low < 0.35 and give.resting and give.shape() == (1.0, 1.0)


def test_the_eye_looks_ahead_and_holds_still_for_whoever_points():
    eye = motion3d.Eye()
    for _ in range(120):
        eye.update(FRAME, (9.0, 0.0), (0.0, -5.0), False)
    assert 0.3 < eye.off[0] <= motion3d.LEAD + 1e-6 and -motion3d.DRAWN <= eye.off[1] < -0.3 and eye.width(1.0) > 1.03
    for _ in range(400):
        eye.update(FRAME, (9.0, 0.0), (0.0, -5.0), True)
    assert max(map(abs, eye.off)) < 0.01 and eye.width(1.0) == pytest.approx(1.0, abs=0.01)
    assert eye.width(0.0) == pytest.approx(motion3d.CLOSE, abs=0.01)
    for _ in range(30):                                                      # blows from all sides, one on another
        eye.hit(1.0, 0.0, 9.0)
        eye.punch.kick(3.0)
        eye.update(FRAME, (0.0, 0.0), None, False)
        assert abs(eye.off[0]) <= 0.61 and 0.85 < eye.width(1.0) < 1.15


def test_a_blade_leaves_a_sheen_where_it_went():
    points = np.zeros((3, 5, 4))
    points[..., 0] = np.linspace(0, 1, 5)
    points[..., 1] = np.linspace(0.8, 1.6, 3)[:, None]
    mats, tints = effects3d.swoosh(points[..., :3], np.linspace(0, 1, 5), effects3d.STEEL, 1.0)
    assert len(mats) == len(tints) == 3 * 4 and np.isfinite(mats).all() and np.isfinite(tints).all() and tints.min() >= 0.0
    assert tints[3].sum() > tints[0].sum(), "brightest where the blade is"
    assert len(cast3d.Hero.REACH) == len(data.WEAPONS)


# ---------------------------------------------------------------- the scene
def _calm_test(engine, calm):  # noqa: F811
    """Everything that can move the hero, the picture or the neighbours, all at once."""
    g = _open(engine, 4, empty=True, calm=calm)
    _room(g)
    foe = _foe(g, "brute", 1, 0)
    foe.hp = foe.max_hp = 900
    engine.step(30)
    v, most = g.view, [0.0] * 5
    v.life.next = 0.0
    for i in range(90):
        if i % 20 == 0:
            g.w.hp = g.w.max_hp
            g._act("move", 1, 0)
        engine.step(1)
        now = (float(np.abs(v.lamp.swing).max()), abs(v.give.x) + abs(v.give.z), max((abs(s.give.x) + s.give.down for s in v.folk.values()), default=0.0), max(map(abs, v.eye.off)), float(v.life.about))
        most = [max(a, b) for a, b in zip(most, now, strict=True)]
    return g, most


def test_the_scene_has_weight_and_reduced_motion_takes_it_away(engine):  # noqa: F811
    _g, lively = _calm_test(engine, False)
    assert min(lively[:4]) > 0.02, lively
    g, calm = _calm_test(engine, True)
    assert calm == [0.0] * 5
    assert g.view.eye.width(1.0) == 1.0


def test_the_flame_hangs_from_the_crook_and_lights_from_there(engine):  # noqa: F811
    g = _open(engine, 1, empty=True)
    _room(g)
    engine.step(120)
    v = g.view
    still = np.array(v.flame)
    v.lamp.jolt(3.0, 0.0)
    moved = []
    for _ in range(20):
        engine.step(1)
        moved.append(np.array(v.flame) - still)
    assert 0.03 < np.abs([m[0] for m in moved]).max() < 0.5 and np.abs(moved).max() < 0.6


def test_whoever_you_strike_is_driven_back_and_stays_on_the_tile(engine):  # noqa: F811
    g = _open(engine, 4, empty=True)
    _room(g)
    foe = _foe(g, "grunt", 1, 0)
    foe.hp = foe.max_hp = 900
    engine.step(20)
    g.w.rng.seed(5)
    far = []
    for _ in range(12):
        g.w.hp = g.w.max_hp
        g._act("move", 1, 0)
        for _ in range(12):
            engine.step(1)
            far.append(g.view.folk[foe.uid].give.x)
    assert 0.08 < max(far) < 0.75 * 1.5 and min(far) > -0.3, "away from you, and never onto the next tile"


def test_you_do_not_fall_before_the_blow_has_landed(engine):  # noqa: F811
    g = _open(engine, 2, empty=True)
    w = g.w
    _room(g)
    foe = _foe(g, "brute", 1, 0)
    engine.step(10)
    w.events.append(("bump", foe, w.px, w.py))
    w._hurt_player(99, "Moss Brute", armour=False)
    g._events((w.px, w.py))
    assert not w.alive and g.health() > 0
    engine.step(2)
    assert g.view.end == 0.0 and g.health() > 0
    engine.step(12)
    assert g.view.end > 0.0 and g.health() == 0


def test_a_shot_in_the_air_is_on_the_picture_and_the_bar_is_full(engine):  # noqa: F811
    g = _open(engine, 7, empty=True)
    w = g.w
    _room(g)
    engine.step(10)
    v, full = g.view, w.hp
    w.events.append(("bolt", w.px + 4, w.py, w.px, w.py, (150, 160, 255)))
    w._hurt_player(5, "Glim Mage", armour=False)
    g._events((w.px, w.py))
    engine.step(2)
    ball = v.kit.bits.ball
    way = [t[2][:, 0, 3].max() for t in v.tails if t[0] is ball]
    engine.step(4)
    assert way and max(t[2][:, 0, 3].max() for t in v.tails if t[0] is ball) < way[0] and g.health() == full, "it comes nearer"
    engine.step(12)
    assert not [t for t in v.tails if t[0] is ball] and g.health() == full - 5


# ---------------------------------------------------------------- who else lives there
@pytest.mark.parametrize("realm", list(REALM_AT))
def test_whoever_comes_by_is_where_you_see_the_floor_and_in_nobodys_way(realm):
    w = World(31)
    while w.depth < REALM_AT[realm]:
        w.descend_to(w.depth + 1)
    came = set()
    for start in range(4):
        rooms = sorted(w.floor.rooms, key=lambda r: -r[2] * r[3])
        x, y, rw, rh = rooms[start % len(rooms)]
        w.px, w.py = x + rw // 2, y + rh // 2
        w.refresh_vision()
        life = life3d.Life(start)
        flame = art3d.at(w.px, w.py, 2.0)
        for _ in range(60 * 40):
            for who, spot, noise in life.update(FRAME, realm, w, flame, 0.0):
                came.add(who)
                assert who in life3d.VISITS[realm][0] and noise == life3d.NOISE.get(who)
                assert (round(spot[0]), round(spot[1])) in w.visible
            for r in (life.rat, life.fish):
                if r is not None:
                    at = r["from"][0] + r["way"] * r["gone"], r["from"][1]
                    tile = (int(at[0] // 1.5), int(at[1] // 1.5))
                    assert tile in w.visible and tile not in w.mon_at
            assert len(life.bats) <= 16 and len(life.drops) < 8
    assert len(came) >= len(set(life3d.VISITS[realm][0])) - 1, came


def test_they_make_room_for_whoever_steps_there():
    w = World(31)
    x, y, rw, rh = max(w.floor.rooms, key=lambda r: r[2] * r[3])
    w.px, w.py = x + rw // 2, y + rh // 2
    w.mons, w.mon_at, w.items = [], {}, {}
    w.refresh_vision()
    life = life3d.Life(2)
    assert next(at for at in (life.visit("rat", w) for _ in range(50)) if at)
    r = life.rat
    tile = (int((r["from"][0] + r["way"] * 1.6) // 1.5), int(r["from"][1] // 1.5))
    w.mon_at[tile] = object()
    for _ in range(120):
        life.update(FRAME, "undercroft", w, art3d.at(w.px, w.py, 2.0), 0.0)
        if life.rat is None:
            break
    assert life.rat is None
    life.visit("moth", w)
    life.clear()
    assert not life.about


def test_life_has_a_chance_of_its_own_and_goes_by_the_particles_setting():
    w = World(8)
    while w.depth < 7:
        w.descend_to(w.depth + 1)
    x, y, rw, rh = max(w.floor.rooms, key=lambda r: r[2] * r[3])
    w.px, w.py = x + rw // 2, y + rh // 2
    w.refresh_vision()
    own = w.rng.getstate()
    random.seed(4)
    np.random.seed(4)
    want = random.random(), np.random.random()
    random.seed(4)
    np.random.seed(4)
    drops = []
    for density in (1.0, 0.0):
        life = life3d.Life(6, density)
        drops.append(sum(who == "drop" for _ in range(60 * 60) for who, *_ in life.update(FRAME, "sunken", w, art3d.at(w.px, w.py, 2.0), 0.0)))
    assert drops[0] > 8 and drops[1] == 0
    assert (random.random(), np.random.random()) == want and w.rng.getstate() == own


def test_the_scene_shows_who_it_lets_be_heard(engine, monkeypatch):  # noqa: F811
    for depth, who in ((1, "rat"), (4, "bats"), (7, "fish"), (1, "moth")):
        g = _open(engine, depth, seed=11, empty=True)
        _room(g)
        engine.step(20)
        v = g.view
        v.life.next = 1e9
        assert next((at for at in (v.life.visit(who, g.w) for _ in range(60)) if at), None), who
        shown = 0
        for _ in range(170):
            engine.step(1)
            parts = v.life.pose(v.kit.beasts, (v.flame[0], v.flame[2]))
            shown = max(shown, len(parts))
            assert all(np.isfinite(m).all() and len(m) == len(t) for _p, _mat, m, t in parts)
        assert shown >= 2, who


def test_a_step_in_the_water_rings_and_one_on_stone_does_not(engine):  # noqa: F811
    rings = {}
    for depth in (1, 7):
        g = _open(engine, depth, empty=True)
        _room(g)
        g.view.life.next = 1e9
        engine.step(20)
        g.view.fx.clear()
        g._act("move", 1, 0)
        most = 0
        for _ in range(12):
            engine.step(1)
            most = max(most, len(g.view.fx.rings))
        rings[depth] = most
    assert rings[7] >= 1 and rings[1] == 0


def test_a_find_is_heard_felt_and_gone(app, monkeypatch):
    g = _hall(app)
    w = g.w
    w.oil = 50.0
    for way, kind, d in ((1, "gold", {"n": 12}), (-1, "oil", {})):
        w.items[(w.px + way, w.py)] = FloorItem(w.px + way, w.py, kind, d)
        ears = _Ears(g, monkeypatch)
        g._act("move", way, 0)
        _pass(g, 0.2)
        assert ears.named(sound.FINDS[kind]) and ears.rumbles and (w.px, w.py) not in w.items
