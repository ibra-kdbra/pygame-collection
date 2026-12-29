"""Astro Drift's feel: every sound is there and clean, each moment is heard and felt once and from where it is, the tug and the
saucers have weight but the game never changes for it, and whoever the radio picks up is seen on that side, far below the field."""

import math
import random
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.config import HEIGHT, WIDTH
from arcadium.games.astro_drift import art3d, cast3d, effects3d, life3d, motion3d, sound, view3d
from arcadium.games.astro_drift import field3d as fd
from arcadium.games.astro_drift import game as ad
from arcadium.games.base import by_id

from .test_astro_drift_3d import IDLE, Pilot, _clear, _daily, _open, _state, _until, engine  # noqa: F401 - the engine window, once for these tests too
from .test_astro_drift_art import Recorder

ASSETS = Path(ad.__file__).parents[2] / "assets" / "audio"
HUMS = {"ad_burn", "ad_jets", "ad_big", "ad_small"}
SOURCE = Path(ad.__file__).read_text()


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    assert set(sound.loops()) == {sound.air(p) for p in sound.BEDS} | HUMS
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.6 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    assert set(art3d.LOOKS) == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(sound.CRUSTS)
    assert all(sound.place(w, zen) == art3d.place_of(w, zen) for w in range(1, 40) for zen in (False, True))
    far = {name for what, _least, _most in sound.FAR.values() for name, _v in what}
    asked = far | set(sound.SOON) | set(sound.CRUSTS.values()) | set(re.findall(r'"(ad_[a-z0-9]+)"', SOURCE))
    assert asked == set(sound.SHOTS) | HUMS
    assert far == set(life3d.LASTS), "whatever is heard far off is seen there"
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 6.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


def test_every_recording_belongs_to_a_sound():
    """A file nobody asks for would never be heard, and its sound would stay a synthesized one."""
    takes = {f.name.split(".")[0] for f in (ASSETS / "sfx").glob("ad_*.ogg")}
    assert takes <= set(sound.SHOTS) and set(sound.SOON) | set(sound.CRUSTS.values()) <= takes
    assert {f.stem for f in (ASSETS / "loops").glob("ad_*.ogg")} <= set(sound.loops())


def test_the_gamepad_can_do_what_it_is_asked():
    for kind, (low, high, ms, weight) in ad.RUMBLE.items():
        assert 0.0 <= low <= 1.0 and 0.0 <= high <= 1.0 and max(low, high) > 0.1 and 40 <= ms <= 650 and weight >= 0, kind
    asked = set(re.findall(r'self\.feel\("(\w+)"', SOURCE))
    assert asked | {"large", "middle", "small"} == set(ad.RUMBLE)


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
        if name.startswith("ad_"):                                           # (menus and trophies have sounds of their own)
            assert 0.0 < volume <= 1.0 and 0.4 < pitch < 2.6 and -1.0 <= pan <= 1.0, (name, volume, pitch, pan)
            self.plays.append((name, volume, pitch, pan))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]

    @property
    def names(self):
        return [p[0] for p in self.plays]

    def clear(self):
        self.loops, self.plays, self.rumbles = {}, [], []


def _field(app, rocks=((0, 1100.0, 100.0),), wave=2, mode="Classic", ship=(640.0, 360.0)):
    """A game in the classic window with these rocks (size, x, y, and how fast they fly), and nobody else to come."""
    app.settings["reduced_motion"] = False
    app.storage.game("astro_drift")["seen_help"] = True
    app.launch(by_id("astro_drift"), mode)
    g = app.current_game
    g.wave, g.started, g.invuln, g.saucer_t, g.beat_t = wave, True, 0.0, 1e9, 1e9
    g.rocks = [ad.Rock(x, y, *(v or (0.0, 0.0)), size, random.Random(i)) for i, (size, x, y, *v) in enumerate(rocks)]
    g.sx, g.sy, g.svx, g.svy, g.sang = *ship, 0.0, 0.0, 0.0
    g._far_t = 1e9                                          # nothing far off, unless it is what the test is about
    g._controls = lambda: dict(IDLE)
    return g


def _pass(g, seconds, **hand):
    if hand:
        g._controls = lambda: {**IDLE, **hand}
    for _ in range(round(seconds * 60)):
        g.update(1 / 60)


@pytest.mark.parametrize("place,wave,mode", [("rings", 1, "Classic"), ("thaw", 4, "Classic"), ("forge", 9, "Classic"), ("reef", 11, "Classic"), ("home", 1, "Zen")])
def test_every_place_has_its_own_stone_and_it_is_deeper_when_it_is_larger(app, monkeypatch, place, wave, mode):
    g = _field(app, [(0, 200.0, 300.0), (1, 640.0, 300.0), (2, 1100.0, 300.0)], wave, mode)
    assert g.place() == place
    ears = _Ears(g, monkeypatch)
    for r in list(g.rocks):
        g._felt = [0, 0.0]
        g._break_rock(r, 1.0, 0.0, True)
    crusts = ears.named(sound.CRUSTS[place])
    assert len(crusts) == 3 and crusts[0][2] < crusts[1][2] < crusts[2][2] and crusts[0][1] > crusts[2][1]
    assert crusts[0][3] < -0.2 and abs(crusts[1][3]) < 0.01 and crusts[2][3] > 0.2, "each from where it was"
    assert ears.rumbles == [ad.RUMBLE[k][:3] for k in ("large", "middle", "small")]
    assert len(ears.named("ad_heart")) == 1, "only the last of a rock lets its heart go"


def test_hearts_climb_a_scale_and_start_again(app, monkeypatch):
    g = _field(app, [(2, 300.0 + 60 * i, 600.0) for i in range(8)])
    ears = _Ears(g, monkeypatch)
    for _ in range(6):
        g._break_rock(g.rocks[0], 1.0, 0.0, True)
        _pass(g, 0.3)
    up = [p[2] for p in ears.named("ad_heart")]
    assert up == [sound.climb(i) for i in range(6)] and up == sorted(up) and len(set(up)) == 6
    _pass(g, 1.6)
    g._break_rock(g.rocks[0], 1.0, 0.0, True)
    assert ears.named("ad_heart")[-1][2] == up[0]


def test_what_a_saucer_breaks_is_heard_but_not_felt(app, monkeypatch):
    g = _field(app, [(1, 200.0, 300.0), (1, 1100.0, 300.0)])
    ears = _Ears(g, monkeypatch)
    g._break_rock(g.rocks[0], 1.0, 0.0, False)
    g._break_rock(g.rocks[0], 1.0, 0.0, True)
    theirs, yours = ears.named(sound.CRUSTS["rings"])
    assert theirs[1] < yours[1] and ears.rumbles == [ad.RUMBLE["middle"][:3]]


def test_the_engine_burns_as_long_as_you_let_it(app, monkeypatch):
    g = _field(app, ship=(200.0, 360.0))
    ears = _Ears(g, monkeypatch)
    _pass(g, 0.5)
    assert "ad_burn" not in ears.loops and "ad_jets" not in ears.loops and sound.air("rings") in ears.loops
    _pass(g, 0.4, thrust=True)
    level, pan = ears.loops["ad_burn"]
    assert level > 0.3 and pan < -0.2 and ears.names.count("ad_kick") == 1 and ears.rumbles == [ad.RUMBLE["kick"][:3]]
    ears.clear()
    _pass(g, 0.8, thrust=False)
    ears.clear()
    _pass(g, 0.1)
    assert "ad_burn" not in ears.loops
    _pass(g, 0.4, rot=1.0)
    turning = ears.loops["ad_jets"][0]
    assert turning > 0.05 and "ad_burn" not in ears.loops
    _pass(g, 0.8, rot=0.0)
    ears.clear()
    _pass(g, 0.3, brake=True)
    assert 0.0 < ears.loops["ad_jets"][0] < turning + 0.02, "gas slows it down as well"


def test_a_ship_that_shoots_does_not_stutter_or_shake(app, monkeypatch):
    g = _field(app)
    ears = _Ears(g, monkeypatch)
    _pass(g, 2.0, fire=True)
    shots = ears.named("ad_fire")
    assert len(shots) == g.shots and len(shots) > 6 and {p[2] for p in shots} <= {0.96, 1.0, 1.04} and not ears.rumbles


@pytest.mark.parametrize("size", [0, 1, 2])
def test_a_close_shave_is_heard_once_when_it_is_closest(app, monkeypatch, size):
    from arcadium.games.astro_drift.shapes import ROCK_RADIUS

    miss = ROCK_RADIUS[size] + ad.SHIP_R + ad.CLOSE * 0.5
    g = _field(app, [(size, 460.0, 360.0 - miss, 150.0, 0.0), (size, 460.0, 360.0 + miss + 2 * ad.CLOSE, 150.0, 0.0)])
    ears = _Ears(g, monkeypatch)
    heard_at = []
    for _ in range(170):
        g.update(1 / 60)
        if ears.named("ad_near") and not heard_at:
            heard_at.append(g.rocks[0].x)
    assert len(ears.named("ad_near")) == 1 and abs(heard_at[0] - 640.0) < 12.0, "the other one was too far away"
    assert len(ears.rumbles) == 1 and g.alive


def test_no_shave_on_what_flies_beside_you_or_while_you_are_safe(app, monkeypatch):
    g = _field(app, [(1, 640.0, 300.0)])
    ears = _Ears(g, monkeypatch)
    _pass(g, 1.0)
    assert not ears.named("ad_near"), "it stands there"
    g = _field(app, [(1, 500.0, 290.0, 200.0, 0.0)])
    ears = _Ears(g, monkeypatch)
    g.invuln = 5.0
    _pass(g, 1.5)
    assert not ears.named("ad_near")


def test_a_jump_from_the_first_note_to_the_next_one(app, monkeypatch):
    g = _field(app, ship=(300.0, 360.0))
    ears = _Ears(g, monkeypatch)
    monkeypatch.setattr(ad.AstroDrift, "jump_risk", 0.0)                     # it goes well
    _pass(g, 1 / 60, jump=True)
    g._controls = lambda: dict(IDLE)
    assert ears.names == ["ad_jump"] and ears.plays[0][3] < 0.0 and ears.rumbles == [ad.RUMBLE["jump"][:3]]
    _pass(g, ad.JUMP_TIME + 0.05)
    assert ears.names == ["ad_jump", "ad_arrive"] and g.alive
    ears.clear()
    _pass(g, 0.3)
    _pass(g, 1 / 60, jump=True)
    g._controls = lambda: dict(IDLE)
    assert ears.names == ["ad_wait"] and ears.rumbles == [ad.RUMBLE["wait"][:3]], "not yet"
    assert g.jump_t <= 0
    ears.clear()
    _pass(g, g.jump_cd + 0.05)
    assert ears.names == ["ad_ready"] and not ears.rumbles


def test_a_ship_lost_and_the_next(app, monkeypatch):
    g = _field(app)
    ears = _Ears(g, monkeypatch)
    g._kill_ship()
    assert ears.names == ["ad_lost"] and ears.rumbles == [ad.RUMBLE["lost"][:3]]
    _pass(g, 4.0, thrust=True)
    assert g.alive and ears.names.count("ad_back") == 1 and ad.RUMBLE["back"][:3] in ears.rumbles


def test_a_small_thing_never_cuts_a_big_one_short(app, monkeypatch):
    g = _field(app)
    ears = _Ears(g, monkeypatch)
    for kind in ("wreck", "small", "kick", "large"):
        g.feel(kind)
    assert ears.rumbles == [ad.RUMBLE["wreck"][:3]]
    g.feel("lost")
    assert ears.rumbles[-1] == ad.RUMBLE["lost"][:3]
    _pass(g, 0.8)
    g.feel("small")
    assert ears.rumbles[-1] == ad.RUMBLE["small"][:3], "it is over by now"
    g.feel("fly")
    g.feel("kick")
    assert ears.rumbles[-1] == ad.RUMBLE["kick"][:3], "the flight is only a murmur: anything may cut it short"


@pytest.mark.parametrize("big", [True, False])
def test_a_saucer_is_known_by_its_voice_and_heard_where_it_is(app, monkeypatch, big):
    g = _field(app)
    ears = _Ears(g, monkeypatch)
    s = ad.Saucer(big, True, 300.0, random.Random(1))
    s.shot_t, s.turn_t, s.x = 9.0, 9.0, 60.0
    g.saucers = [s]
    _pass(g, 0.5)
    mine, other = ("ad_big", "ad_small") if big else ("ad_small", "ad_big")
    left = ears.loops[mine][1]
    assert other not in ears.loops and left < -0.4
    s.x = 1050.0
    _pass(g, 0.5)
    assert ears.loops[mine][1] > 0.4
    s.shot_t = 0.0
    _pass(g, 1 / 60)
    assert ears.names.count("ad_efire" if big else "ad_dart") == 1
    g._kill_saucer(s)
    ears.clear()
    _pass(g, 1.0)
    ears.clear()
    _pass(g, 0.1)
    assert not HUMS & set(ears.loops)


def test_the_field_beats_faster_as_it_empties_and_is_felt_at_the_end(app, monkeypatch):
    counts = []
    for n in (10, 1):
        g = _field(app, [(0, 100.0 + 110 * i, 60.0) for i in range(n)])
        g.beat_t = 0.0
        ears = _Ears(g, monkeypatch)
        _pass(g, 4.0)
        beats = [name for name in ears.names if name.startswith("ad_beat")]
        assert all(a != b for a, b in zip(beats, beats[1:], strict=False)), "its two notes take turns"
        counts.append((len(beats), len(ears.rumbles)))
    assert counts[1][0] > counts[0][0] and counts[0][1] == 0 and counts[1][1] == counts[1][0]


def test_a_wave_is_heard_from_the_last_rock_to_the_next_ones(app, monkeypatch):
    for wave, flies in ((2, False), (3, True)):
        g = _field(app, [(2, 300.0, 200.0)], wave)
        ears = _Ears(g, monkeypatch)
        g._break_rock(g.rocks[0], 1.0, 0.0, True)
        _pass(g, 3.0)
        order = [n for n in ears.names if n in ("ad_clear", "ad_flawless", "ad_fly", "ad_rise", "ad_wave")]
        assert order == ["ad_fly"] * flies + ["ad_flawless", "ad_rise", "ad_wave"] and g.wave == wave + 1
        assert ad.RUMBLE["clear"][:3] in ears.rumbles


def test_two_places_are_heard_on_the_way_from_one_to_the_other(app, monkeypatch):
    g = _field(app, [(2, 300.0, 200.0)], 3)
    ears = _Ears(g, monkeypatch)
    _pass(g, 1.5)
    full = ears.loops[sound.air("rings")][0]
    assert set(ears.loops) == {sound.air("rings")} and full == pytest.approx(sound.BED_LEVEL["rings"])
    g._break_rock(g.rocks[0], 1.0, 0.0, True)
    ears.clear()
    _pass(g, 0.5)
    assert {sound.air("rings"), sound.air("thaw")} <= set(ears.loops) and ears.loops[sound.air("rings")][0] < full
    _pass(g, 1.5)
    ears.clear()
    _pass(g, 0.1)
    assert sound.air("rings") not in ears.loops and sound.air("thaw") in ears.loops


def test_no_more_than_the_mixer_has_room_for(app, monkeypatch):
    from arcadium.core.audio import LOOP_CHANNELS

    g = _field(app, mode="Classic")
    g._controls, g.lives, g.next_life, most = Pilot(g), 99, 1 << 60, 0
    ears = _Ears(g, monkeypatch)
    for i in range(60 * 90):
        g.saucer_t = min(g.saucer_t, 4.0)
        ears.loops = {}
        g.update(1 / 60)
        most = max(most, len(ears.loops))
        if i % 900 == 899 and g.wave_state != "gap":
            _clear(g)
    assert 3 <= most <= LOOP_CHANNELS and g.wave > 5


def test_zens_multiplier_rings_at_every_whole_number(app, monkeypatch):
    g = _field(app, mode="Zen")
    ears = _Ears(g, monkeypatch)
    for _ in range(200):
        g._count_more(ad.MULT_ROCK)
    steps = ears.named("ad_step")
    assert g.mult == ad.MULT_MOST == 10.0 and len(steps) == 9 and [p[2] for p in steps] == sorted({p[2] for p in steps})


def test_when_the_three_minutes_are_over_the_engine_goes_out_and_the_ship_glides_on(app, monkeypatch):
    g = _field(app, mode="Zen", rocks=[(0, 1200.0, 700.0)])
    ears = _Ears(g, monkeypatch)
    _pass(g, 1.0, thrust=True)
    g.zen_left = 0.01
    _pass(g, 0.1)
    assert g.over and g.alive and not g.thrusting
    x = g.sx
    _pass(g, 1.0)
    ears.clear()
    _pass(g, 0.2)
    assert g.sx > x and "ad_burn" not in ears.loops


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    for place, wave in (("rings", 1), ("thaw", 4), ("forge", 7), ("reef", 10), ("home", 1)):
        g = _field(app, wave=wave, mode="Zen" if place == "home" else "Classic")
        ears = _Ears(g, monkeypatch)
        g._ear, g._far_t = random.Random(4), 1.0
        state, dice = random.getstate(), g.dice.getstate()
        for _ in range(60 * 90):
            g._sounds(1 / 60)
        assert set(ears.names) == {n for n, _v in sound.FAR[place][0]} and 5 <= len(ears.plays) <= 14, place
        assert all(a != b for a, b in zip(ears.names, ears.names[1:], strict=False)), "never the same one twice in a row"
        for name, _v, _p, pan in ears.plays:
            low, high = sound.WHERE.get(name, (-0.85, 0.85))
            assert 0.25 <= abs(pan) <= 0.85 and low - 0.01 <= pan <= high + 0.01, (name, "each of them is on one side, where it can be seen")
        assert random.getstate() == state and g.dice.getstate() == dice, "nobody else's chance is used"


@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_the_same_hand_gets_the_same_game_whatever_is_heard(app, monkeypatch, mode):
    """What is heard, and when, comes from a chance of its own."""
    runs = []
    for ear in (1, 2):
        app.storage.game("astro_drift")["seen_help"] = True
        app.launch(by_id("astro_drift"), mode, daily=_daily(mode))
        g = app.current_game
        g._ear, g._far_t, g.started, g.lives, g._controls = random.Random(ear), ear * 1.5, True, 9, Pilot(g)
        seen = []
        for i in range(60 * 40):
            g.update(1 / 60)
            if i % 10 == 0:
                seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1] and runs[0][-1][3] > 5


# ---------------------------------------------------------------- the weight of the ships
def _tug(**kw):
    return SimpleNamespace(**{"sang": 0.0, "thrusting": False, "braking": False, "alive": True, "started": True, "sx": 640.0, "sy": 360.0, "svx": 0.0, "svy": 0.0, **kw})


@pytest.mark.parametrize("fps", [30, 60, 144])
def test_the_tug_leans_into_a_turn_and_swings_back(fps):
    for way in (-1.0, 1.0):
        f, g = motion3d.Flight(), _tug()
        most = []
        for i in range(fps):
            if i < fps // 2:
                g.sang += way * motion3d.TURN / fps
            f.update(g, 1 / fps)
            most.append(f.roll)
        assert most[fps // 2 - 1] * way == pytest.approx(motion3d.BANK, abs=0.12), "over to the side it turns to"
        assert max(abs(v) for v in most) <= 0.75
        for _ in range(fps):
            f.update(g, 1 / fps)
        assert abs(f.roll) < 0.01


def test_a_turn_across_half_a_circle_is_still_a_turn():
    """The angle may start again at the other end: that is not a somersault."""
    f, g = motion3d.Flight(), _tug(sang=math.pi - 0.01)
    f.update(g, 1 / 60)
    g.sang = -math.pi + 0.01
    f.update(g, 1 / 60)
    assert 0.0 < f.turning < 0.2


def test_shots_knock_it_back_by_a_few_centimetres_at_most():
    f, g = motion3d.Flight(), _tug()
    for i in range(200):
        if i % 8 == 0:
            f.fired()
        f.update(g, 1 / 60)
        assert 0.0 <= f.back <= motion3d.KICK
    for _ in range(40):
        f.update(g, 1 / 60)
    assert f.back < 1e-3 and f.flare == 0.0


def test_the_flame_gulps_when_it_is_lit_and_the_nozzle_stays_hot_for_a_while():
    f, g = motion3d.Flight(), _tug(thrusting=True)
    lengths = []
    for i in range(180):
        f.update(g, 1 / 60)
        lengths.append(f.length(i / 60))
    assert max(lengths[:15]) > np.mean(lengths[60:]) + 0.08 and min(lengths[30:]) > 0.3
    assert f.heat > 0.7
    g.thrusting = False
    for _ in range(20):
        f.update(g, 1 / 60)
    assert f.length(3.0) < 0.03 and f.heat > 0.4
    for _ in range(400):
        f.update(g, 1 / 60)
    assert f.heat < 0.05


def test_gas_turns_it_the_way_it_turns():
    """What pushes a nose to the right blows out to the left."""
    for way in (-1.0, 1.0):
        f, g = motion3d.Flight(), _tug()
        for _ in range(20):
            g.sang += way * motion3d.TURN / 60
            f.update(g, 1 / 60)
        jets = f.jets()
        push = sum(-(at[0] * blows[1] - at[1] * blows[0]) * hard for at, blows, hard in jets)        # the turn it gives the ship
        assert len(jets) == 2 and push * way > 0
    f, g = motion3d.Flight(), _tug(braking=True)
    for _ in range(20):
        f.update(g, 1 / 60)
    jets = f.jets()
    assert len(jets) == 2 and all(blows[0] > 0 for _at, blows, _k in jets) and sum(blows[1] for _at, blows, _k in jets) == 0


def test_a_saucers_lamps_gather_before_it_fires_and_only_then():
    s = ad.Saucer(True, True, 300.0, random.Random(1))
    s.x, s.shot_t = 400.0, 2.0
    assert motion3d.Sway.gathers(s) == 0.0
    s.shot_t = motion3d.CHARGE / 2
    half = motion3d.Sway.gathers(s)
    s.shot_t = 0.0
    assert 0.1 < half < 0.5 and motion3d.Sway.gathers(s) == 1.0
    s.x = -40.0
    assert motion3d.Sway.gathers(s) == 0.0, "from out there it can't fire"
    s.x, s.shot_t = WIDTH - 1.0, 0.3
    assert motion3d.Sway.gathers(s) == 0.0, "and it will be gone by then"


def test_a_saucer_rocks_when_it_changes_course_and_when_it_fires():
    s = ad.Saucer(False, True, 300.0, random.Random(1))
    w = motion3d.Sway()
    w.update([s], 1 / 60)
    s.vy = 120.0
    w.update([s], 1 / 60)
    leans = []
    for _ in range(240):
        w.update([s], 1 / 60)
        leans.append(w.lean(s))
    assert max(map(abs, leans)) > 0.03 and max(map(abs, leans)) <= 0.45 and abs(leans[-1]) < 0.01
    w.fired(s, 0.0)
    x, y = w.pushed(s)
    assert -0.12 < x < 0.0 and abs(y) < 1e-9, "away from its shot"
    w.update([], 1 / 60)
    assert not w.known and w.lean(s) == 0.0 and w.pushed(s) == (0.0, 0.0)


def test_new_pieces_are_hot_and_spin_and_calm_down():
    rocks = [ad.Rock(300.0 + 50 * i, 300.0, 0.0, 0.0, i % 3, random.Random(i)) for i in range(4)]
    f = motion3d.Fresh()
    f.born(rocks[2:])
    turns, heats = [], []
    for _ in range(300):
        f.update(rocks, 1 / 60)
        heats.append(f.heat(rocks))
        turns.append(f.turn(rocks[2]))
    heats = np.array(heats)
    assert not heats[:, :2].any() and heats[0, 2:].min() > 0.9 and heats[-1].max() < 0.01 and (np.diff(heats[:, 2]) <= 0).all()
    steps = np.abs(np.diff(turns))
    assert (np.diff(steps) <= 1e-9).all() and 0.5 < abs(turns[-1]) < 3.0 and steps[-1] < 1e-4
    assert f.turn(rocks[0]) == 0.0
    f.update(rocks[:2], 1 / 60)
    assert not f.known, "those that are gone are forgotten"


def test_the_camera_leans_after_the_ship_and_keeps_the_whole_field_in_the_picture():
    for x, y, vx, vy in ((0.0, 0.0, -520.0, -520.0), (WIDTH, HEIGHT, 520.0, 520.0)):
        gaze, g = motion3d.Gaze(), _tug(sx=x, sy=y, svx=vx, svy=vy)
        steps = [gaze.update(g, 1 / 60) for _ in range(600)]
        lean = steps[-1]
        assert math.copysign(1, lean[0]) == math.copysign(1, vx) and 0.1 < math.hypot(*lean) < 0.6
        assert max(math.dist(a, b) for a, b in zip(steps, steps[1:], strict=False)) < 0.02, "it is never in a hurry"
        for aspect in (4 / 3, 16 / 9, 32 / 9):
            swing, nearer = gaze.pose()
            assert nearer == 0.0 and 0.0 < math.hypot(*swing) < math.radians(4)
            cam = art3d.camera(aspect, lean, swing=swing)
            for u, v in ((0, 0), (WIDTH, 0), (0, HEIGHT), (WIDTH, HEIGHT)):
                at = art3d.on_screen(cam, aspect, u, v)
                assert 0.0 < at[0] < 1.0 and 0.0 < at[1] < 1.0
                assert art3d.aim(cam, aspect, *at) == pytest.approx((u, v), abs=1e-6), "you still hit what you point at"


def test_a_game_opens_low_over_the_field_and_is_in_its_place_before_it_matters():
    """The camera comes up from beside your ship. If you begin at once it hurries, and it never lets go of what it looks at."""
    took = []
    for started in (False, True):
        gaze, g = motion3d.Gaze(), _tug(sx=640.0, sy=360.0, svx=0.0, svy=0.0, started=started)
        gaze.open()
        steps = 0
        while gaze.opening > 0.0:
            swing, nearer = gaze.pose()
            cam = art3d.camera(16 / 9, back=nearer, swing=swing)
            assert art3d.on_screen(cam, 16 / 9, 640.0, 360.0) == pytest.approx((0.5, 0.5), abs=0.12)
            assert cam.position[1] > 8.0
            gaze.update(g, 1 / 60)
            steps += 1
        took.append(steps / 60)
        assert gaze.pose()[1] == 0.0
    assert took[0] == pytest.approx(motion3d.OPENING, abs=0.05) and took[1] < 0.4
    gaze.open()
    gaze.update(g, 1 / 60, True)
    assert gaze.opening == 0.0 and gaze.pose() == ((0.0, 0.0), 0.0), "with reduced motion it is there from the start"


def test_with_reduced_motion_nothing_leans_swings_or_spins():
    f, g = motion3d.Flight(), _tug(thrusting=True)
    for _ in range(30):
        g.sang += 0.1
        f.fired(True)
        f.update(g, 1 / 60, True)
        assert f.roll == f.lift == f.back == 0.0
    assert f.length(0.3, True) == f.length(0.9, True)
    s, w = ad.Saucer(True, True, 300.0, random.Random(1)), motion3d.Sway()
    w.update([s], 1 / 60, True)
    s.vy = 90.0
    w.fired(s, 1.0, True)
    w.update([s], 1 / 60, True)
    assert w.lean(s) == 0.0 and w.pushed(s) == (0.0, 0.0)
    r, fresh = ad.Rock(300.0, 300.0, 0.0, 0.0, 1, random.Random(1)), motion3d.Fresh()
    fresh.born([r])
    fresh.update([r], 0.5)
    assert fresh.turn(r, True) == 0.0
    assert motion3d.Gaze().update(_tug(sx=0.0, svx=300.0), 1 / 60, True) == (0.0, 0.0)


# ---------------------------------------------------------------- what flies off
def test_what_breaks_off_sinks_out_of_the_light_so_that_nobody_takes_it_for_a_rock():
    fx = effects3d.Effects(art3d.LOOKS["rings"], 3)
    fx.split(ad.Rock(640.0, 360.0, 0.0, 0.0, 0, random.Random(1)))
    for _ in range(54):
        fx.update(1 / 60)
    i = fx.crust.alive
    early = fx.crust.pos[i, 1].mean()
    for _ in range(54):
        fx.update(1 / 60)
    i = fx.crust.alive
    late = fx.crust.pos[i, 1]
    assert len(i) and late.mean() < early - 1.0 and late.mean() < -1.5
    assert (fx.crust.scale[i] < 0.12).all(), "and none is half as big as the smallest that can hurt"


def test_embers_only_stay_behind_a_burning_engine_and_as_many_at_any_frame_rate():
    counts = []
    for fps in (30, 60, 144):
        fx = effects3d.Effects(art3d.LOOKS["forge"], 3)
        made, spawn = [], fx.embers.spawn
        fx.embers.spawn = lambda pos, *a, made=made, spawn=spawn, **k: (made.append(np.array(pos)), spawn(pos, *a, **k))
        for _ in range(fps):
            fx.wake(640.0, 360.0, 0.0, 100.0, 0.0, 1 / fps)
        at = np.concatenate(made)
        assert (at[:, 0] < 0.0).all(), "they come out behind it"
        counts.append(len(at))
    assert all(abs(n - effects3d.EMBERS) <= 1 for n in counts)
    none = effects3d.Effects(art3d.LOOKS["forge"], 3, 0.0)
    none.wake(640.0, 360.0, 0.0, 0.0, 0.0, 1.0)
    assert not len(none.embers.alive)


# ---------------------------------------------------------------- who else is out there
@pytest.fixture(scope="module")
def folk():
    return life3d.Folk(None)


ASPECT = 16 / 9


def _drawn(life, folk):
    rec = Recorder()
    life.draw(rec, folk, ASPECT)
    return rec


def _seen_at(rec, bright: float = 0.02):
    """Where in the picture (-1 to 1 across) everything drawn is, with how deep it lies under the field and its light."""
    cam = art3d.camera(ASPECT)
    q = cam.projection(ASPECT) @ cam.view()
    out = []
    for _name, _d, m, tint in rec.calls:
        for at, light in zip(m, tint, strict=True):
            if np.max(light[:3]) > bright:
                p = q @ at[:, 3]
                out.append((p[0] / p[3], p[1] / p[3], float(at[:3, 3] @ art3d.DOWN), float(np.max(light[:3]))))
    return np.array(out).reshape(-1, 4)


def _alone(seed, key, density=1.0):
    """What goes on in a place, without the dust."""
    life = life3d.Life(seed, density)
    life.motes = life.motes[:0]
    life.update(1 / 60, key, ASPECT)
    return life


@pytest.mark.parametrize("key", list(sound.BEDS))
def test_whoever_is_heard_is_seen_on_that_side_and_leaves_again(folk, key):
    for name, _volume in sound.FAR[key][0]:
        low, high = sound.WHERE.get(name, (-0.85, 0.85))
        for n, pan in enumerate(p for p in (-0.8, -0.4, 0.4, 0.8) if low <= p <= high):
            life = _alone(n, key)
            life.heard(name, pan, ASPECT)
            shown, sides = 0, []
            for i in range(round(life3d.LASTS[name] * 20) + 2):
                life.update(1 / 20, key, ASPECT)
                at = _seen_at(_drawn(life, folk))
                inside = at[(np.abs(at[:, 0]) < 1.0) & (np.abs(at[:, 1]) < 1.0)]
                if i < 60 and len(inside):                                   # (as long as it is to be heard)
                    shown += 1
                    sides.append(np.average(inside[:, 0], weights=inside[:, 3]))
            assert shown > 10, (name, pan, "nobody can see it")
            assert np.mean(sides) * pan > 0.0, (name, pan, "where it is heard, it is seen")
            assert not life.on and not len(_seen_at(_drawn(life, folk))), (name, "it is still there")


@pytest.mark.parametrize("key", list(sound.BEDS))
def test_nobody_gets_in_the_way(folk, key):
    """All of it passes far under the field, and there is never much of it."""
    life, hand = life3d.Life(3), random.Random(2)
    for i in range(20 * 60):
        if i % 20 == 0:
            life.heard(hand.choice(sound.FAR[key][0])[0], hand.choice((-0.5, 0.5)), ASPECT)
        life.update(1 / 20, key, ASPECT)
        if i % 7:
            continue
        rec = _drawn(life, folk)
        at = _seen_at(rec, 0.0)
        assert at[:, 2].min() > 7.9 and len(rec.calls) < 40 and sum(len(m) for _n, _d, m, _t in rec.calls) < 1400
        near = at[at[:, 2] < 100.0]
        assert near[:, 3].max(initial=0.0) < 1.0, "what is not so far away is dim"
    assert len(life.on) <= 6 and all([w for w, _t, _d in life.on].count(name) <= 1 for name in life3d.PASSING)


def test_everybody_is_left_behind_on_the_way_to_another_place(folk):
    life = _alone(1, "thaw")
    life.heard("ad_crack", -0.5, ASPECT)
    life.heard("ad_comet", -0.5, ASPECT)
    life.update(0.5, "thaw", ASPECT)
    assert len(_seen_at(_drawn(life, folk)))
    for _ in range(30):
        life.update(1 / 60, "thaw", ASPECT, speed=1.0)
    assert not life.on
    life.update(1 / 60, "forge", ASPECT)
    assert life.key == "forge" and not life.on


def test_life_has_a_chance_of_its_own_and_nobody_comes_with_reduced_motion(folk):
    state = random.getstate(), np.random.get_state()[1].tolist()
    for key in sound.BEDS:
        life = life3d.Life(2)
        life.update(1 / 60, key, ASPECT)
        for name, _v in sound.FAR[key][0]:
            life.heard(name, 0.5, ASPECT, calm=True)
        assert not life.on
        none = _alone(2, key, 0.0)                          # Particles 0: no dust, streams or plumes, but whoever else is heard still comes
        for name, _v in sound.FAR[key][0]:
            none.heard(name, 0.4, ASPECT)
        assert {w for w, _t, _d in none.on}.isdisjoint({"ad_grains", "ad_slag", "ad_spores", "ad_geyser", "ad_erupt"}) and none.on
        none.update(0.2, key, ASPECT)
        assert len(_seen_at(_drawn(none, folk)))
    assert (random.getstate(), np.random.get_state()[1].tolist()) == state
    assert len(life3d.Life(1, 0.5).motes) == life3d.MOTES // 2 and not len(life3d.Life(1, 0.0).motes)


# ---------------------------------------------------------------- all of it together, in the engine window
def test_the_view_shows_who_the_game_hears(engine):  # noqa: F811
    g = _open(engine, wave=5)
    g._far_t = 0.01
    _until(engine, lambda: g.view.life.on, 30)
    name = g.view.life.on[0][0]
    assert name in {n for n, _v in sound.FAR["thaw"][0]}
    g = _open(engine, wave=5, calm=True)
    g._far_t = 0.01
    engine.step(30)
    assert not g.view.life.on


def test_the_trip_is_heard_when_the_picture_sets_off(engine, monkeypatch):  # noqa: F811
    g = _open(engine, wave=3)
    ears = _Ears(g, monkeypatch)
    _clear(g)
    assert "ad_fly" not in ears.names
    _until(engine, lambda: g.view.trip is not None)
    assert ears.names.count("ad_fly") == 1
    _until(engine, lambda: g.view.trip is None)
    assert ears.names.count("ad_fly") == 1 and g.view.here == "thaw"
    assert ears.loops[sound.air("thaw")][0] > 0.05


def test_every_moment_moves_the_ship_and_not_the_game(engine):  # noqa: F811
    g = _open(engine, wave=6, draw=True)
    v = g.view
    before = _state(g)
    g.bullets.append([640.0, 360.0, 900.0, 0.0, 1.0])
    v.event("fire")
    assert v.flight.flare > 0 and v.flight.back > 0
    v.event("near", rock=g.rocks[0])
    v.event("wait")
    assert v.flight.bank.velocity != 0
    v.event("arrive", x=640.0, y=360.0)
    assert v.flight.shape() == 0.0 and v.fx.dashes
    v.event("beat")
    assert v.pulse > 0
    v.event("pieces", rocks=g.rocks[-2:])
    assert v.fresh.heat(g.rocks)[-1] == 1.0
    g.bullets.pop()
    assert _state(g) == before
    v.draw(engine.engine.gfx)


def test_what_is_drawn_stays_where_the_rules_have_it(engine):  # noqa: F811
    """However it leans and whatever knocks it about, the ship is seen where it can be hit, and so are saucers."""
    cast = cast3d.Cast(None, art3d.LOOKS["rings"])
    f = cast.flight
    s = ad.Saucer(True, True, 300.0, random.Random(1))
    s.x, s.t = 400.0, 2.0
    g = SimpleNamespace(rocks=[], coming=[], saucers=[s], bullets=[], ebullets=[], alive=True, jump_t=0.0, sx=700.0, sy=400.0, sang=0.7, invuln=0.0, started=True, wave_t=0.0,
                        thrusting=True, braking=True)
    for i in range(120):
        g.sang += 0.07
        if i % 5 == 0:
            f.fired()
            cast.sway.fired(s, 1.0)
        f.update(g, 1 / 60)
        cast.sway.update(g.saucers, 1 / 60)
        rec = Recorder()
        cast.draw(rec, g, (0, 0, WIDTH, HEIGHT), i / 60)
        (at, _k), = rec.named("paint")
        assert math.dist(at, (g.sx, g.sy)) <= motion3d.KICK * fd.METRE + 0.01
        (at, _k), = rec.named("brass")
        assert math.dist(at, (s.x, s.y)) <= 0.11 * fd.METRE


def test_a_trip_takes_the_camera_back_a_little_and_brings_it_home(engine):  # noqa: F811
    g = _open(engine, wave=3)
    v = g.view
    home = v.cam.position[1]
    _clear(g)
    _until(engine, lambda: v.trip is not None)
    far = []
    while v.trip is not None:
        engine.step(1)
        far.append(v.cam.position[1])
    engine.step(1)
    assert home * (1 + 0.8 * view3d.BACK) < max(far) < home * (1 + 1.2 * view3d.BACK)
    assert v.cam.position[1] == pytest.approx(home, rel=0.002)
