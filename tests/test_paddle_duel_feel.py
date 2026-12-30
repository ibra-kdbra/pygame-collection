"""Paddle Duel's feel: every sound is there and clean, each moment is heard and felt once and from where it is, ball, paddles and
whoever sits there have weight but the match never changes for it, and whoever comes by is seen on the side they are heard from."""

import ast
import math
import random
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.engine import mesh
from arcadium.games.paddle_duel import art3d, cast3d, effects3d, hud3d, life3d, motion3d, sound, view3d
from arcadium.games.paddle_duel import game as pd

from .test_paddle_duel_3d import EASY, FIELD, HARD, INFO, TWO, USUAL, _hands, _open, _picture, _same_dice, _state, engine  # noqa: F401 - the engine window, once for these tests too
from .test_paddle_duel_art import Recorder, rooms  # noqa: F401 - and the four rooms

ASSETS = Path(pd.__file__).parents[2] / "assets" / "audio"
HUMS = {"pd_roll", "pd_race", "pd_rod", "pd_works"}
SOURCE = Path(pd.__file__).read_text()
STEP = 1 / 60


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    assert set(sound.loops()) == {sound.air(p) for p in sound.PLACES} | HUMS
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.6 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    assert set(art3d.LOOKS) == set(sound.PLACES) == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(sound.CAT)
    assert all(sound.room(mode) == art3d.room_of(mode) for mode in (*INFO.modes, None))
    far = {name for what, _least, _most in sound.FAR.values() for name, _v in what}
    asked = far | set(sound.SOON) | set(sound.GLAD.values()) | set(re.findall(r'"(pd_[a-z0-9]+)"', SOURCE))
    assert asked == set(sound.SHOTS) | HUMS
    assert far == set(life3d.LASTS), "whatever is heard far off is seen there"
    assert set(sound.WHERE) | set(sound.LEAD) <= far
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 7.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


def test_every_recording_belongs_to_a_sound():
    """A file nobody asks for would never be heard, and its sound would stay a synthesized one."""
    takes = {f.name.split(".")[0] for f in (ASSETS / "sfx").glob("pd_*.ogg")}
    assert takes <= set(sound.SHOTS) and set(sound.SOON) | set(sound.GLAD.values()) <= takes
    assert {f.stem for f in (ASSETS / "loops").glob("pd_*.ogg")} == {sound.air(p) for p in sound.PLACES}


def test_the_gamepad_can_do_what_it_is_asked():
    for kind, (low, high, ms, weight) in pd.RUMBLE.items():
        assert 0.0 <= low <= 1.0 and 0.0 <= high <= 1.0 and max(low, high) > 0.1 and 40 <= ms <= 650 and weight > 0, kind
    asked = {name for line in SOURCE.splitlines() if "self.feel(" in line for name in re.findall(r'"(\w+)"', line)}
    assert asked | {"last"} == set(pd.RUMBLE)


def test_the_target_scene_can_be_played_on_after_a_point():
    """Its stand-in for keyboard, pointer and gamepad knows everything the game asks for: rumble as well."""
    source = (Path(pd.__file__).parents[3] / "tools" / "demos" / "paddle_duel_target.py").read_text()
    hands, = [n for n in ast.parse(source).body if isinstance(n, ast.ClassDef) and n.name == "Hands"]
    knows = {n.name for n in ast.walk(hands) if isinstance(n, ast.FunctionDef)} | {n.target.id for n in hands.body if isinstance(n, ast.AnnAssign)} \
        | {n.attr for n in ast.walk(hands) if isinstance(n, ast.Attribute)}
    assert set(re.findall(r"\b(?:self\.input|inp)\.(\w+)", SOURCE)) - knows == {"finger_pos"}, "(which only the classic window asks for)"


def test_a_rally_climbs_a_scale_and_never_off_the_keyboard():
    up = [sound.climb(n) for n in range(1, 60)]
    assert up[0] == 1.0 and up[: sound.TOP + 1] == sorted(set(up[: sound.TOP + 1])) and max(up) < 5.0
    semis = {round(12 * math.log2(p)) % 12 for p in up}
    assert semis == set(sound.SCALE), "five notes that go with everything"
    assert min(up[sound.TOP:]) > 3.0, "and it stays up there"


# ---------------------------------------------------------------- when they are heard, and what the gamepad does
class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.g = g
        self.clear()
        monkeypatch.setattr(g.app.audio, "loop", self._loop)
        monkeypatch.setattr(g.app.audio, "play", self._play)
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def _loop(self, key, _make, volume, pan=0.0):
        assert 0.0 < volume <= 1.0 and -1.0 <= pan <= 1.0, key
        self.loops[key] = (volume, pan)

    def _play(self, name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0):
        if name.startswith("pd_"):                                           # (menus and trophies have sounds of their own)
            assert 0.0 < volume <= 1.0 and 0.4 < pitch < 5.0 and -1.0 <= pan <= 1.0, (name, volume, pitch, pan)
            self.plays.append((name, volume, pitch, pan))
            self.when.append((name, round(self.g.time, 4)))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]

    @property
    def names(self):
        return [p[0] for p in self.plays]

    def at(self, name):
        """When it was heard, by the game's clock."""
        return [t for n, t in self.when if n == name]

    def clear(self):
        self.loops, self.plays, self.when, self.rumbles = {}, [], [], []


def _match(app, mode=USUAL, scores=(0, 0), rally=0, ball=None, pads=(390, 390)):
    """A match in the classic window, with nobody at the paddles and nothing far off."""
    app.settings["reduced_motion"] = False
    app.storage.game("paddle_duel")["seen_help"] = True
    app.launch(INFO, mode)
    g = app.current_game
    _same_dice(g)
    g._far_t = 1e9
    g._keyboard_axes = lambda: (0.0, 0.0)
    g.scores, g.rally, g.paddle_y = list(scores), rally, [float(y) for y in pads]
    if g.cpu:
        g.cpu.update = lambda *_a, **_k: 0.0
    if ball is not None:
        g.state = "play"
        g.ball.x, g.ball.y, g.ball.vx, g.ball.vy = (float(v) for v in ball)
    return g


def _pass(g, seconds):
    for _ in range(round(seconds * 60)):
        g.update(STEP)


def _felt(kind, k=1.0):
    low, high, ms, _w = pd.RUMBLE[kind]
    return low * k, high * k, ms


def test_a_hit_is_heard_from_its_side_and_the_ball_rings_higher_every_time(app, monkeypatch):
    g = _match(app, TWO, ball=(640, 390, 900, 0))
    ears = _Ears(g, monkeypatch)
    _pass(g, 5.0)
    leather, rings = ears.named("pd_paddle"), ears.named("pd_ring")
    assert len(leather) == len(rings) == g.rally >= 4
    assert [p[3] > 0 for p in leather] == [i % 2 == 0 for i in range(len(leather))], "right, left, right"
    assert min(abs(p[3]) for p in leather) > 0.5
    assert [p[2] for p in rings] == [sound.climb(n + 1) for n in range(len(rings))]
    assert leather[-1][1] >= leather[0][1], "the faster, the louder"
    assert not ears.named("pd_tip") and not ears.named("pd_swipe") and not ears.named("pd_wall")


def test_only_your_own_paddle_shakes_the_gamepad(app, monkeypatch):
    g = _match(app, TWO, ball=(640, 390, 900, 0))
    ears = _Ears(g, monkeypatch)
    while g.rally < pd.PRESSURE_FROM:
        n, mine, was = len(ears.rumbles), g.rally % 2 == 1, g.rally         # (the first hit is on the right)
        g.update(STEP)
        if g.rally != was:
            assert len(ears.rumbles) == n + mine, g.rally
    assert all(ms == pd.RUMBLE["hit"][2] and 0 < low <= pd.RUMBLE["hit"][0] for low, _h, ms in ears.rumbles)


def test_the_very_end_of_a_paddle_is_brass(app, monkeypatch):
    for off, brass in ((0.5, 0), (0.95, 1)):
        g = _match(app, TWO, ball=(200, 390, -900, 0))
        g.paddle_y[0] = 390.0 - off * (g.ph / 2 + pd.BALL_R)
        ears = _Ears(g, monkeypatch)
        _pass(g, 0.2)
        assert g.rally == 1 and len(ears.named("pd_tip")) == brass
        assert ears.rumbles[0][2] == pd.RUMBLE["hit"][2] and (ears.rumbles[0][1] > ears.rumbles[0][0]) == bool(brass), "it is felt as something hard"


def test_a_swipe_is_heard_as_much_as_it_spins(app, monkeypatch):
    loud = []
    for speed in (0.2, 0.6, 1.0):
        g = _match(app, TWO, ball=(200, 390, -900, 0))
        ears = _Ears(g, monkeypatch)
        monkeypatch.setattr(g, "_move_paddles", lambda _dt, _axes, g=g, speed=speed: g.paddle_vy.__setitem__(0, speed * pd.PLAYER_SPEED))
        _pass(g, 0.2)
        assert g.rally == 1
        loud.append(sum(p[1] for p in ears.named("pd_swipe")))
    assert loud[0] == 0.0 < loud[1] < loud[2]


def test_a_rail_is_heard_where_the_ball_meets_it(app, monkeypatch):
    for x in (300, 980):
        g = _match(app, TWO, ball=(x, 200, 60, -700))
        ears = _Ears(g, monkeypatch)
        _pass(g, 0.4)
        (_n, _v, _p, pan), = ears.named("pd_wall")
        assert pan * (x - 640) > 0.05 * abs(x - 640) and not ears.rumbles


def test_a_long_rally_ratchets_until_the_paddles_are_as_short_as_they_get(app, monkeypatch):
    g = _match(app, TWO, ball=(640, 390, 900, 0))
    ears = _Ears(g, monkeypatch)
    while g.rally < pd.PRESSURE_FROM + pd.PRESSURE_SPAN + 4:
        g.update(STEP)
    clicks = ears.named("pd_ratchet")
    assert len(clicks) == pd.PRESSURE_SPAN and [p[2] for p in clicks] == sorted(p[2] for p in clicks)
    assert sum(r == _felt("ratchet") for r in ears.rumbles) == pd.PRESSURE_SPAN // 2, "your own hit is enough on your side"
    ears.clear()
    g.ball.x, g.ball.y, g.ball.vy, g.ball.vx = 1100.0, 640.0, 0.0, 900.0     # and past it
    g.paddle_y[1] = 200.0
    _pass(g, 0.6)
    assert len(ears.named("pd_spring")) == 1, "out they come again"


def test_a_match_begins_with_a_key_that_is_wound_and_counts_to_the_serve(app, monkeypatch):
    for mode, wound in ((USUAL, 1), (TWO, 0)):
        g = _match(app, mode)
        ears = _Ears(g, monkeypatch)
        _pass(g, 0.5)
        assert not ears.plays
        g._keyboard_axes = lambda: (0.4, 0.0)
        g.update(STEP)
        g._keyboard_axes = lambda: (0.0, 0.0)
        _pass(g, pd.SERVE_TIME + 0.1)
        assert len(ears.named("pd_wind")) == wound and all(p[3] > 0.5 for p in ears.named("pd_wind"))
        assert [p[2] for p in ears.named("pd_count")] == [sound.COUNT[n] for n in (3, 2, 1)]
        assert sound.COUNT[3] < sound.COUNT[2] < sound.COUNT[1] < 1.0, "up to the note it is served on"
        gaps = np.diff(ears.at("pd_count") + ears.at("pd_launch"))
        assert len(ears.named("pd_launch")) == 1 and np.allclose(gaps, pd.SERVE_TIME / 3, atol=0.03)
        assert ears.rumbles == [_felt("launch")]


@pytest.mark.parametrize("mode", INFO.modes)
@pytest.mark.parametrize("scorer", [0, 1])
def test_a_point_is_heard_from_the_edge_to_the_next_serve(app, monkeypatch, mode, scorer):
    s = 1 if scorer == 0 else -1
    g = _match(app, mode, ball=(640 + 470 * s, 600, 900 * s, 0), pads=(200, 200))
    ears = _Ears(g, monkeypatch)
    _pass(g, 0.2 + pd.GOAL_PAUSE + pd.SERVE_QUICK + 0.2)
    assert g.points_played == 1 and g.rally == 0 and g.state == "play"
    yours = scorer == 0 or mode == TWO
    count = {n: ears.names.count(n) for n in set(ears.names)}
    him = {} if mode == TWO else {"pd_sigh": 1} if scorer == 0 else {sound.GLAD[g.room]: 1}
    assert count == {"pd_edge": 1, "pd_point" if yours else "pd_against": 1, "pd_throw": 1, "pd_land": 1, "pd_count": 3, "pd_launch": 1, **him}
    assert ears.named("pd_edge")[0][3] * s > 0.5 and all(p[3] > 0.5 for name in him for p in ears.named(name)), "from the end it is at, and he sits on the right"
    assert ears.rumbles == [_felt("point" if scorer == 0 else "against"), _felt("launch")]
    assert ears.at("pd_land")[0] - ears.at("pd_throw")[0] == pytest.approx(effects3d.THROW, abs=0.03), "it is heard when it is seen to come down"


def test_everybody_has_a_way_of_his_own_to_be_pleased():
    assert set(sound.GLAD) == {k for k, look in art3d.LOOKS.items() if look.who} and len(set(sound.GLAD.values())) == 3
    for key, look in art3d.LOOKS.items():
        if look.who:
            assert sound.GLAD[key] == "pd_" + motion3d.GLAD[look.who], "what he is heard to do is what he does"


def test_the_last_point_but_one_is_announced(app, monkeypatch):
    for scores, told in (((4, 2), 0), ((5, 2), 1), ((5, 6), 1)):
        g = _match(app, scores=scores, ball=(1150, 600, 900, 0), pads=(200, 200))
        ears = _Ears(g, monkeypatch)
        _pass(g, 1.5)
        assert len(ears.named("pd_last")) == told, scores


@pytest.mark.parametrize(("mode", "winner"), [(EASY, 0), (EASY, 1), (HARD, 1), (TWO, 0), (TWO, 1)])
def test_the_end_of_a_match_is_one_thing_and_not_a_point_as_well(app, monkeypatch, mode, winner):
    s = 1 if winner == 0 else -1
    g = _match(app, mode, scores=(6, 6), ball=(640 + 470 * s, 600, 900 * s, 0), pads=(200, 200))
    ears = _Ears(g, monkeypatch)
    _pass(g, 1.35)
    won = winner == 0 or mode == TWO
    assert g.over and g.winner == winner
    assert ears.names.count("pd_won") == won and ears.names.count("pd_lost") == (not won)
    assert not {"pd_point", "pd_against", "pd_last", "pd_sigh", "pd_throw"} & set(ears.names)
    assert ears.names.count("pd_rundown") == (mode != TWO and winner == 0), "he has run down"
    assert ears.names.count(sound.GLAD.get(g.room, "-")) == (mode != TWO and winner == 1)
    assert ears.names.count("pd_mrr") == 1, "somebody has woken the cat"
    assert ears.names.count("pd_slow") == 1 and ears.rumbles == [_felt("slow"), _felt("won" if winner == 0 else "lost")], "everybody has seen it coming"


def test_the_cat_has_something_to_say_about_a_long_rally(app, monkeypatch):
    for rally, says in ((pd.LONG - 1, 0), (pd.LONG, 1)):
        g = _match(app, rally=rally, ball=(1150, 600, 900, 0), pads=(200, 200))
        ears = _Ears(g, monkeypatch)
        _pass(g, 1.2)
        assert len(ears.named("pd_meow")) == says
        assert all(p[3] == sound.CAT["salon"] for p in ears.named("pd_meow")), "it lies on its chair"


def test_a_small_thing_never_cuts_a_big_one_short(app, monkeypatch):
    g = _match(app)
    ears = _Ears(g, monkeypatch)
    for kind in ("point", "hit", "ratchet", "launch"):
        g.feel(kind)
    assert ears.rumbles == [_felt("point")]
    g.feel("won")
    assert ears.rumbles[-1] == _felt("won")
    _pass(g, 0.6)
    g.feel("ratchet")
    assert ears.rumbles[-1] == _felt("ratchet"), "it is over by now"


# ---------------------------------------------------------------- what goes on and on
def test_a_slow_ball_rolls_and_a_fast_one_sings_and_both_are_where_it_is(app, monkeypatch):
    heard = {}
    for speed in (440, 1200):
        for x in (300, 900):
            g = _match(app, TWO, ball=(x, 390, speed, 0))
            ears = _Ears(g, monkeypatch)
            for _ in range(20):
                g.ball.x = float(x)
                g.update(STEP)
            heard[speed, x] = {k: ears.loops.get(k, (0.0, 0.0)) for k in ("pd_roll", "pd_race")}
    for x in (300, 900):
        assert heard[440, x]["pd_roll"][0] > 5 * heard[440, x]["pd_race"][0]
        assert heard[1200, x]["pd_race"][0] > 5 * heard[1200, x]["pd_roll"][0]
        assert heard[440, x]["pd_roll"][1] * (x - 640) > 0 and heard[1200, x]["pd_race"][1] * (x - 640) > 0
    g = _match(app, TWO)
    ears = _Ears(g, monkeypatch)
    _pass(g, 1.0)
    assert set(ears.loops) == {sound.air("terrace")}, "while nothing moves there is only the evening"


def test_a_rod_is_heard_while_its_paddle_moves(app, monkeypatch):
    for side in (0, 1):
        g = _match(app, TWO, ball=(640, 390, 1, 0))
        ears = _Ears(g, monkeypatch)
        g._keyboard_axes = lambda side=side: tuple(1.0 if s == side else 0.0 for s in (0, 1))
        _pass(g, 0.2)
        level, pan = ears.loops["pd_rod"]
        assert level > 0.05 and pan * (1 if side else -1) > 0.5
        g._keyboard_axes = lambda: (0.0, 0.0)
        _pass(g, 0.6)
        ears.clear()
        _pass(g, 0.1)
        assert "pd_rod" not in ears.loops


def test_his_works_run_faster_when_he_has_to_hurry_and_stop_when_he_has_lost(app, monkeypatch):
    g = _match(app, ball=(300, 390, 1, 0))
    ears = _Ears(g, monkeypatch)
    _pass(g, 0.5)
    quiet = ears.loops["pd_works"][0]
    g.cpu.update = lambda *_a, **_k: g.cpu.max_speed
    _pass(g, 0.3)
    assert ears.loops["pd_works"][0] > 4 * quiet and ears.loops["pd_works"][1] > 0.5
    g.cpu.update = lambda *_a, **_k: 0.0
    g.scores = [6, 0]
    g.ball.x, g.ball.y, g.ball.vx = 1150.0, 130.0, 900.0
    _pass(g, 1.2)
    ears.clear()
    _pass(g, 0.05)
    assert g.over and "pd_works" not in ears.loops


def test_a_room_holds_its_breath_in_a_long_rally(app, monkeypatch):
    levels = []
    for rally in (0, 30):
        g = _match(app, TWO, rally=rally, ball=(640, 390, 1, 0))
        ears = _Ears(g, monkeypatch)
        _pass(g, 3.0)
        levels.append(ears.loops[sound.air("terrace")][0])
        assert g.app.audio.intensity == pytest.approx(0.35 if rally == 0 else 1.0, abs=0.05), "and the band joins in"
    assert levels[0] == pytest.approx(sound.BED_LEVEL["terrace"]) and levels[1] < 0.6 * levels[0]


def test_no_more_than_the_mixer_has_room_for(app, monkeypatch):
    from arcadium.core.audio import LOOP_CHANNELS

    for mode in (HARD, TWO):
        g = _match(app, mode)
        del g._keyboard_axes
        if g.cpu:
            del g.cpu.update
        monkeypatch.setattr(g, "_keyboard_axes", _hands(g))
        ears, most = _Ears(g, monkeypatch), 0
        for _ in range(60 * 40):
            ears.loops = {}
            g.update(STEP)
            most = max(most, len(ears.loops))
        assert 3 <= most <= LOOP_CHANNELS and g.best_rally > 3


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    for mode in INFO.modes:
        g = _match(app, mode)
        ears = _Ears(g, monkeypatch)
        g._ear, g._far_t = random.Random(4), 1.0
        state, dice = random.getstate(), g.dice.getstate()
        for _ in range(60 * 120):
            g._sounds(STEP)
        assert set(ears.names) == {n for n, _v in sound.FAR[g.room][0]} and 7 <= len(ears.plays) <= 17, mode
        assert all(a != b for a, b in zip(ears.names, ears.names[1:], strict=False)), "never the same one twice in a row"
        for name, _v, pitch, pan in ears.plays:
            assert pitch == 1.0 or name not in sound.TUNED, (name, "it plays notes, and the band is in G")
            if name == "pd_purr" or name in sound.WHERE:
                assert pan == (sound.CAT[g.room] if name == "pd_purr" else sound.WHERE[name])
            else:
                assert 0.3 <= abs(pan) <= 0.8, (name, "it is on one side, where it can be seen")
        assert random.getstate() == state and g.dice.getstate() == dice, "nobody else's chance is used"


def test_nobody_interrupts_a_long_rally(app, monkeypatch):
    g = _match(app, TWO, rally=pd.PRESSURE_FROM, ball=(640, 390, 1, 0))
    ears = _Ears(g, monkeypatch)
    g._far_t = 0.5
    _pass(g, 6.0)
    assert not ears.plays
    g.rally = 0
    _pass(g, 3.6)                                            # (he comes into sight first, and is heard then)
    assert len(ears.plays) == 1


@pytest.mark.parametrize("mode", [HARD, TWO])
def test_the_same_hands_get_the_same_match_whatever_is_heard(app, monkeypatch, mode):
    """What is heard, and when, comes from a chance of its own."""
    runs = []
    for ear in (1, 2):
        app.storage.game("paddle_duel")["seen_help"] = True
        app.launch(INFO, mode)
        g = app.current_game
        _same_dice(g, 5)
        g._ear, g._far_t = random.Random(ear), ear * 1.5
        monkeypatch.setattr(g, "_keyboard_axes", _hands(g))
        seen = []
        for i in range(60 * 40):
            g.update(STEP)
            if i % 10 == 0:
                seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1] and sum(runs[0][-1][1]) >= 1 and runs[0][-1][3] > 3


# ---------------------------------------------------------------- the weight of things
def _table(**kw):
    """A match, as far as whoever sits there can tell."""
    ball = SimpleNamespace(x=640.0, y=390.0, vx=0.0, vy=0.0)
    g = SimpleNamespace(**{"state": "play", "paddle_y": [390.0, 390.0], "paddle_vy": [0.0, 0.0], "ball": ball, "tense": 0.0, **kw})
    g.pressure = lambda: g.tense
    return g


MIDDLE = (0.0, art3d.BALL, 0.0)


@pytest.mark.parametrize("fps", [30, 60, 144])
def test_a_hit_knocks_a_paddle_back_by_millimetres_and_turns_it_at_its_ends(fps):
    for off in (-1.0, 0.0, 1.0):
        pad, poses = motion3d.Recoil(), []
        pad.hit(1.0, off)
        for _ in range(fps):
            pad.update(1 / fps)
            poses.append(pad.pose)
        back, turn = np.array(poses).T
        assert 0.004 < back.max() <= motion3d.FAR and back.min() >= -0.004 and abs(back[-1]) < 1e-4
        most = turn[np.argmax(np.abs(turn))]
        assert (abs(most) < 1e-9) if off == 0 else 0.015 < most * off <= motion3d.ROUND
        assert abs(turn[-1]) < 1e-3


@pytest.mark.parametrize("fps", [30, 60, 144])
def test_his_body_follows_his_paddle_a_moment_late(fps):
    man, g = motion3d.Manner("croupier"), _table()
    lags = []
    for i in range(2 * fps):
        if i < fps // 2:
            g.paddle_y[1] += 400.0 / fps
        lags.append(man.update(g, MIDDLE, 1 / fps).lag)
    assert min(lags) < -0.005 and max(map(abs, lags)) <= motion3d.LATE and abs(lags[-1]) < 1e-3


def test_he_leans_in_as_the_ball_comes_to_him_and_back_as_it_goes():
    man, g = motion3d.Manner("maestro"), _table()
    g.ball.x, g.ball.vx = 1100.0, 900.0
    for _ in range(60):
        near = man.update(g, MIDDLE, STEP).fore
    g.ball.vx = -900.0
    for _ in range(90):
        gone = man.update(g, MIDDLE, STEP).fore
    assert near > 0.05 and abs(gone) < 0.005


def test_he_never_changes_hands_in_the_middle():
    man, g = motion3d.Manner("bellboy"), _table()
    grips = []
    for y in (300.0, 388.0, 392.0, 388.0, 480.0):
        g.paddle_y[1] = y
        for _ in range(30):
            act = man.update(g, MIDDLE, STEP)
        grips.append(act.grip)
    assert grips == [0.0, 0.0, 0.0, 0.0, 1.0]


@pytest.mark.parametrize("who", ["bellboy", "croupier", "maestro"])
def test_what_he_does_is_seen_when_it_is_heard(who):
    """He rings, taps or rakes in his chips just as the sound of it begins."""
    heard = {False: 0.45, True: 0.75}                                       # (as ``game`` plays it, after a point and after the match)
    for over, after in heard.items():
        man, g = motion3d.Manner(who), _table(state="goal")
        man.point(1, over)
        does, t = [], 0.0
        while t < 3.5:
            t += 1 / 120
            act = man.update(g, MIDDLE, 1 / 120)
            does.append((t, act.does, act.since, act.reach))
        begun = [(t, since) for t, what, since, reach in does if what == motion3d.GLAD[who] and reach > 0.9]
        t, since = begun[0]
        first = {"bellboy": cast3d.DING, "maestro": cast3d.TAPS}.get(who, (0.24,))[0]
        assert t - since + first == pytest.approx(after, abs=0.02), (who, over)
        assert t <= after + 0.01, "his hand is there by then"
        assert does[-1][1] == "" and ("hat" in {d[1] for d in does}) == (over and who == "maestro")


def test_a_point_against_him_is_seen_for_a_moment_and_forgotten():
    man, g = motion3d.Manner("croupier"), _table(state="goal")
    man.point(0, False)
    droops = [man.update(g, MIDDLE, STEP).droop for _ in range(150)]
    assert max(droops) > 0.3 and droops[-1] == 0.0 and man.still == 0.0


def test_he_has_run_down_before_his_photograph_is_taken():
    delay = hud3d.PHOTO_AT
    man, g = motion3d.Manner("maestro"), _table(state="done")
    man.point(0, True)
    keys, t = [], 0.0
    while t < delay + 0.4:
        t += STEP
        act = man.update(g, MIDDLE, STEP)
        keys.append(act.key)
        if t < motion3d.DOWN_AFTER:
            assert man.still == 0.0
        if abs(t - delay) < STEP / 2:
            assert man.still > 0.7 and act.droop > 0.4
    assert man.still == 1.0 and act.eyes < 0.1 and act.droop > 0.6
    assert keys[-1] - keys[-10] < 0.02 < keys[10] - keys[0], "his key has stopped"


def test_the_cat_looks_at_whoever_comes_by_but_not_in_a_long_rally():
    away = np.array((-1.0, 0.0, -2.0))
    for tense, looks in ((0.0, True), (0.8, False)):
        cat, g = motion3d.Nap(), _table(tense=tense)
        for _ in range(120):
            doze = cat.update(g, (0.5, 0.0, 0.0), away, STEP)
        assert (math.dist(doze.look, away) < 0.02) == looks and doze.wide > 0.5, "eyes like saucers either way"


def test_the_cat_wakes_for_a_point_and_sleeps_when_nothing_happens():
    cat, g = motion3d.Nap(), _table(state="idle")
    for _ in range(60 * 9):
        doze = cat.update(g, MIDDLE, None, STEP)
    assert doze.lids < 0.15, "nobody has done anything for nine seconds"
    cat.point()
    jumps = [cat.update(g, MIDDLE, None, STEP) for _ in range(40)]
    assert 0.004 < max(d.jump for d in jumps) <= 0.03 and max(d.lids for d in jumps) > 0.8
    cat.says(0.3)
    mouths = [cat.update(g, MIDDLE, None, STEP).mouth for _ in range(90)]
    assert max(mouths[:15]) == 0.0 and max(mouths) > 0.9 and mouths[-1] == 0.0
    cat.purrs(life3d.LASTS["pd_purr"])
    for _ in range(60):
        doze = cat.update(g, MIDDLE, None, STEP)
    assert doze.lids < 0.15


def test_the_camera_never_moves_while_the_ball_is_in_play():
    gaze = motion3d.Gaze()
    for _ in range(20):
        gaze.update(STEP, False)
    assert gaze.view != ((0.0, 0.0), 1.0), "it is still on its way to the table"
    gaze.update(STEP, True)
    assert gaze.view == ((0.0, 0.0), 1.0)
    for x in (-1.5, 1.5):
        gaze.goal(x)
        for _ in range(40):
            gaze.update(STEP, False)
        (across, _up), close = gaze.view
        assert across * x > 0.05 and 1.0 < close <= motion3d.GLANCE[1]
        gaze.back()
        for _ in range(round(pd.SERVE_QUICK * 60 * 0.75)):
            gaze.update(STEP, False)
        assert abs(gaze.view[0][0]) < 0.002, "and back in good time for the serve"
        gaze.update(STEP, True)
        assert gaze.view == ((0.0, 0.0), 1.0)
    gaze.won(0)
    gaze.back()
    for _ in range(200):
        gaze.update(STEP, False)
    assert gaze.view[0][0] < -0.05, "at the end it stays with whoever has won"


@pytest.mark.parametrize("aspect", [4 / 3, 16 / 9, 21 / 9, 9 / 16])
def test_the_whole_table_stays_in_the_picture_wherever_the_camera_leans(aspect):
    for (across, up), close in (((motion3d.GLANCE[0], 0.0), motion3d.GLANCE[1]), ((-motion3d.FAREWELL[0], 0.0), motion3d.FAREWELL[1]), ((0.0, 0.42), 0.87)):
        cam = art3d.camera(aspect, (across, up), close)
        for x in (-1, 1):
            for z in (-1, 1):
                u, v = art3d.on_screen(cam, aspect, x * (art3d.HALF[0] + art3d.END), 0.0, z * (art3d.HALF[1] + art3d.RIM))
                assert 0.0 < u < 1.0 and 0.0 < v < 1.0, (across, close, u, v)


def test_the_winners_lamps_run_outwards():
    peaks = [max(range(400), key=lambda n, i=i: motion3d.chase(i, n / 400 * 0.5 + 0.3)) for i in range(3)]
    assert peaks == sorted(peaks) and motion3d.chase(2, 0.7, True) == motion3d.chase(2, None) == 1.0
    assert all(0.5 < motion3d.chase(i, t / 60) < 2.5 for i in range(7) for t in range(200))


def test_with_reduced_motion_nobody_leans_nods_waves_or_blinks():
    m, g = motion3d.Motion("maestro"), _table()
    acts, dozes = [], []
    for i in range(400):
        if i % 50 == 0:
            m.hit(i // 50 % 2, 1.0, 0.9)
        if i == 200:
            m.goal(1225.0, 1)
        g.paddle_y[1] = 390.0 + 100 * math.sin(i / 20)
        m.update(g, MIDDLE, np.array((1.0, 0.0, -2.0)), STEP, True)
        acts.append(m.act)
        dozes.append(m.doze)
        assert m.pads[0].pose == m.pads[1].pose == (0.0, 0.0) and m.gaze.view == ((0.0, 0.0), 1.0)
    assert all(a.lag == a.fore == a.up == a.droop == a.tilt == a.key == a.knock == 0.0 and a.eyes == 1.0 and a.does == "" for a in acts)
    assert all(d == cast3d.Doze() for d in dozes)
    m.won(0)
    for _ in range(200):
        m.update(g, MIDDLE, None, STEP, True)
    assert m.act.eyes < 0.1 and m.act.droop == 0.0, "his lamps go out all the same"


# ---------------------------------------------------------------- what flies off
def test_brass_and_spin_throw_sparks_of_their_own():
    def sparks(**kw):
        fx = effects3d.Effects(3)
        fx.hit(132.0, 390.0, 0, 0.5, **kw)
        i = fx.pool.alive
        return len(i), fx.pool.vel[i, 2]

    plain, _ = sparks()
    assert sparks(off=0.95)[0] > plain + 15 and sparks(off=0.5)[0] == plain
    for spin in (-1.0, 1.0):
        n, across = sparks(spin=spin)
        assert n > plain + 10 and across[plain:].mean() * spin > 0.3, "to the side it was swiped to"
    assert sparks(spin=0.3)[0] == plain


def test_only_a_ball_that_has_been_played_for_long_leaves_embers():
    for fps in (30, 60, 144):
        counts = []
        for hot in (0.0, 0.6, 1.0):
            fx, made = effects3d.Effects(3), []
            spawn = fx.pool.spawn
            fx.pool.spawn = lambda pos, *a, spawn=spawn, made=made, **k: (made.append(len(pos)), spawn(pos, *a, **k))
            for _ in range(fps):
                fx.glow(MIDDLE, hot, 1 / fps)
            counts.append(sum(made))
        assert counts[0] == counts[1] == 0 and abs(counts[2] - 60) <= 1, "and as many at any frame rate"


def test_paper_comes_down_for_the_winner_and_then_lies_still():
    fx = effects3d.Effects(3)
    fx.won(1)
    assert len(fx.paper.alive) == effects3d.SHEETS
    for _ in range(150):
        fx.update(STEP)
    i = fx.paper.alive
    down = i[fx.paper.pos[i, 1] < 0.01]
    assert len(down) > 30 and fx.paper.pos[i, 1].min() > 0.0
    turned = fx.falling[down].copy()
    for _ in range(10):
        fx.update(STEP)
    still = fx.falling[down]
    assert np.allclose(still[:, 1], turned[:, 1]) and np.abs(np.sin(still[:, (0, 2)])).mean() < 0.35
    none = effects3d.Effects(3, 0.0)
    none.won(0)
    none.glow(MIDDLE, 1.0, 1.0)
    assert not len(none.paper.alive) and not len(none.pool.alive), "with no particles, no paper"


# ---------------------------------------------------------------- who comes by
def _visit(name, pan, aspect=16 / 9):
    life = life3d.Life(3)
    life.edge = life3d.edge(aspect)
    life.heard(name, pan)
    return life


def _sides(name):
    where = sound.WHERE.get(name)
    return (-0.8, -0.3, 0.3, 0.8) if where is None else (where,)


@pytest.mark.parametrize("aspect", [4 / 3, 16 / 9, 21 / 9])
@pytest.mark.parametrize("key", sound.PLACES)
def test_whoever_is_heard_comes_from_that_side_and_leaves_again(key, aspect):
    cam = art3d.camera(aspect, aside=art3d.ASIDE if art3d.LOOKS[key].who else 0.0)
    for name in {n for n, _v in sound.FAR[key][0]} - {"pd_purr"}:
        for pan in _sides(name):
            life, seen, late = _visit(name, pan, aspect), [], 0.0
            for _ in range(round(life3d.LASTS[name] * 60) + 3):
                v = life.of(name)
                if v is not None:
                    u, w = art3d.on_screen(cam, aspect, *life.where(v))
                    late = v.t
                    if v.t < 0.45 * life3d.LASTS[name] and 0.0 < u < 1.0 and 0.0 < w < 1.0:
                        seen.append(u * 2 - 1)
                life.update(key, STEP)
            assert late > life3d.LASTS[name] - 0.05 and not life.now, (name, "it is still there")
            assert len(seen) > 20, (name, pan, "nobody can see it")
            assert abs(pan) < 0.1 or np.mean(seen) * pan > 0.0, (name, pan, "where it is heard, it is seen")


def test_a_bird_sings_when_it_has_sat_down():
    for name in ("pd_bird", "pd_gull"):
        life, open_at, flying = _visit(name, 0.5), [], []
        for _ in range(round(life3d.LASTS[name] * 120) - 1):
            v = life.of(name)
            _at, _way, flap, beak = life3d.perched(v)
            if beak > 0.05:
                open_at.append(v.t)
            if flap is not None:
                flying.append(v.t)
            life.update("garden", 1 / 120)
        begun = [t for t, before in zip(open_at, [-1.0, *open_at], strict=False) if t - before > 0.012]
        cries = life3d.CRY if name == "pd_gull" else life3d.SONG
        assert np.allclose(begun, [sound.LEAD[name] + s for s in cries], atol=0.02), (name, "its beak opens as it is heard")
        assert any(t < 0.5 for t in flying) and any(t > 3.0 for t in flying) and not set(flying) & set(open_at)


def test_nobody_jumps_from_one_place_to_another():
    for name in ("pd_bird", "pd_gull", "pd_bee", "pd_mouse", "pd_airship", "pd_train", "pd_steamer"):
        life, way = _visit(name, -0.6), []
        while life.now:
            way.append(np.array(life.where(life.now[0]), float))
            life.update("garden", 1 / 120)
        far = max(np.linalg.norm(way[0]), 1.0)
        steps = np.linalg.norm(np.diff(way, axis=0), axis=1)
        assert steps.max() < 0.012 * far + 0.07 and steps.sum() > 0.5, (name, steps.max())


def test_life_has_a_chance_of_its_own_and_nobody_comes_with_reduced_motion(rooms):  # noqa: F811
    state = random.getstate(), np.random.get_state()[1].tolist()
    bits = SimpleNamespace(box=mesh.box(), hot=SimpleNamespace(name="spark"))
    for key in sound.PLACES:
        life = life3d.Life(2)
        for name, _v in sound.FAR[key][0]:
            life.heard(name, 0.5)
        life.update(key, STEP, True)
        assert not life.now and life.visitor is None and life.time == 0.0 and not len(life.sparks.alive)
        pictures = []
        for _ in range(2):
            life.update(key, 0.7, True)
            rec = Recorder()
            life3d.draw(rec, rooms[key], life, bits, True)
            pictures.append([(name, m.tolist(), None if tint is None else np.asarray(tint).tolist()) for name, _d, m, tint in rec.calls])
        assert pictures[0] == pictures[1], (key, "everything keeps still")
        assert life3d.lamps(rooms[key], life, True) == rooms[key].lights
    assert (random.getstate(), np.random.get_state()[1].tolist()) == state


def test_the_fire_flares_when_a_log_settles(rooms):  # noqa: F811
    life = _visit("pd_log", 0.0)
    before = life.logs
    levels = []
    for _ in range(150):
        life.update("salon", STEP)
        levels.append(sum(lamp.intensity for lamp in life3d.lamps(rooms["salon"], life)))
        assert life.flare <= 1.0
    calm = sum(lamp.intensity for lamp in rooms["salon"].lights)
    assert max(levels[:20]) > 1.1 * calm and max(levels[-10:]) < 1.1 * calm and life.logs == before
    assert len({row[:2] for row in life3d.LYING}) == len(life3d.LYING), "and it lies differently afterwards"


def test_the_piano_presses_the_keys_that_are_heard(rooms):  # noqa: F811
    """B D E G and the E again, over a bass: each key goes down as its note begins and comes up again."""
    room, life = rooms["midnight"], _visit("pd_piano", -0.45)
    assert len(room.keys_at) == life3d.KEYS
    whites = (0, 2, 4, 5, 7, 9, 11)                                          # (the lowest is a C, as its black keys show)
    played = sorted((at, 12 * (key // 7) + whites[key % 7] - 43) for at, key, _long in life3d.TUNE)      # semitones over the G in the middle
    assert played == [(0.0, -12), (0.0, 4), (0.26, 7), (0.52, 9), (0.78, -8), (0.78, 12), (1.30, -5), (1.30, 9)]
    bits = SimpleNamespace(box=mesh.box(), hot=SimpleNamespace(name="spark"))
    down = []
    for _ in range(round(life3d.LASTS["pd_piano"] * 60) - 1):
        rec = Recorder()
        life3d.draw(rec, room, life, bits)
        (_n, _d, m, _t), = [c for c in rec.calls if c[1] is room.free["key"][0]]
        down.append((life.of("pd_piano").t, set(np.nonzero(np.abs(m - np.array(room.keys_at)).max(axis=(1, 2)) > 1e-3)[0].tolist())))
        life.update("midnight", STEP)
    for at, key, _long in life3d.TUNE:
        times = [t for t, keys in down if key in keys]
        assert min(t for t in times if t > at - 0.02) < at + 0.06, (at, key)
    assert not down[-1][1]


# ---------------------------------------------------------------- all of it together, in the engine window
@pytest.mark.parametrize("mode", INFO.modes)
def test_whoever_comes_by_can_be_seen_past_everything_that_stands_there(engine, mode):  # noqa: F811
    """The same frame with and without them: something is different, on the side they are heard from."""
    g = _open(engine, mode, draw=True)
    v = g.view
    life = v.sight.life
    life.edge = life3d.edge(v.aspect)

    def shot(*now):
        life.now, life.time = list(now), 3.0
        v.shoot(engine.engine.gfx)
        return _picture(engine)

    bare = shot()
    assert np.abs(shot() - bare).max() <= 2.0, "the same moment is the same picture"
    for name in sorted({n for n, _v in sound.FAR[v.key][0]} - {"pd_purr"}):
        for pan in _sides(name)[::3]:
            differs = np.abs(shot(life3d.Visit(name, pan, 0.25 * life3d.LASTS[name])) - bare).max(axis=2) > 24
            _ys, xs = np.nonzero(differs)
            assert len(xs) > 60, (name, pan, len(xs))
            assert abs(pan) < 0.1 or (xs.mean() / bare.shape[1] * 2 - 1) * pan > 0, (name, pan, xs.mean())


def test_the_view_shows_who_the_game_hears(engine):  # noqa: F811
    for calm in (False, True):
        g = _open(engine, USUAL, calm=calm)
        g._far_t, g._last_far = 0.01, "pd_purr"
        engine.step(3)
        now = g.view.sight.life.now
        assert [v.what for v in now] == [g._last_far][: not calm] and g._last_far in life3d.LASTS
    g = _open(engine, USUAL)
    g._ear = SimpleNamespace(uniform=lambda a, _b: a, choice=lambda what: what[-1])
    g._far_t = 0.01
    engine.step(40)
    assert g._last_far == "pd_purr" and g.view.sight.motion.cat.lids < 0.3, "it purrs with its eyes closed"


def test_every_moment_moves_the_picture_and_not_the_match(engine):  # noqa: F811
    g = _open(engine, USUAL, scores=(5, 6), ball=(500, 300, 700, 100), draw=True)
    v = g.view
    sight, motion = v.sight, v.sight.motion
    before = _state(g)
    v.event("hit", x=132.0, y=300.0, side=0, hard=0.8, off=0.9, spin=0.7)
    sight.step(g, STEP)
    assert motion.pads[0].pose[0] > 0 and motion.pads[0].pose[1] != 0 and max(map(abs, motion.pads[1].pose)) < 1e-3
    v.event("last", side=1)
    lamps = set()
    for _ in range(30):
        sight.step(g, STEP)
        lamps.add(round(view3d._lamp(sight, 1, 2), 3))
    assert len(lamps) > 10, "his lamps breathe"
    v.event("cat", after=0.1)
    v.event("heard", what="pd_mouse", pan=0.5)
    sight.step(g, STEP)
    assert sight.life.visitor is not None and motion.cat.meow is not None
    v.event("goal", x=1225.0, y=300.0, vx=800.0, vy=100.0, scorer=0)
    assert sight.flight.at is not None and motion.man.sad == 0.0 and motion.gaze.want[0] > 0
    v.event("serve")
    assert motion.gaze.want[0] == 0.0
    v.event("won", winner=0)
    assert motion.cheer == 0.0 and motion.man.down == 0.0 and len(sight.fx.paper.alive)
    assert _state(g) == before
    v.draw(engine.engine.gfx)
    engine.back_to_hub()


def test_your_paddle_does_not_drift_when_the_camera_leans(engine):  # noqa: F811
    """The pointer stands still. Whatever the camera does after a point, the paddle under it hardly stirs, and none of it in play."""
    g = _open(engine, USUAL, ball=(640, 390, 500, 0))
    v = g.view
    v.sight.step(g, STEP)
    at = v.screen(FIELD.x + 40, 480.0)
    assert v.aim(at)[1] == pytest.approx(480.0, abs=0.5)
    v.event("goal", x=1225.0, y=300.0, vx=800.0, vy=100.0, scorer=0)
    g.state, most = "goal", 0.0
    for _ in range(60):
        v.sight.step(g, STEP)
        most = max(most, abs(v.aim(at)[1] - 480.0))
    assert most < 45.0
    g.state = "play"
    v.sight.step(g, STEP)
    assert v.aim(at)[1] == pytest.approx(480.0, abs=0.5)


def test_a_whole_match_with_everybody_in_it_costs_what_was_planned(engine, monkeypatch):  # noqa: F811
    """With all visitors of a room at once, sparks and paper."""
    for mode in (EASY, HARD):
        g = _open(engine, mode, scores=(6, 5), rally=14, ball=(500, 300, 900, 100), draw=True)
        v = g.view
        for name, _v in sound.FAR[v.key][0]:
            v.event("heard", what=name, pan=0.5)
        v.event("won", winner=0)
        v.event("hit", x=132.0, y=300.0, side=0, hard=1.0, off=0.95, spin=1.0)
        for _ in range(12):
            v.sight.step(g, STEP)
        v.shoot(engine.engine.gfx)
        s = v.r.stats
        assert s["drawn"] <= 115 and s["shadow_drawn"] <= 65 and s["lamp_drawn"] <= 100, s
        assert engine.engine.ctx.error == "GL_NO_ERROR"
        engine.back_to_hub()
