"""Skyline Stack's feel: every sound is there and clean, each moment is heard and felt once, a slab is loudest and level
where you let it go, the tower gives and settles, and whoever is about never gets in the way."""

import math
import random
import re
from pathlib import Path

import numpy as np
import pytest

from arcadium.core.audio import LOOP_CHANNELS
from arcadium.games.base import by_id
from arcadium.games.skyline_stack import art3d, city3d, life3d, motion3d, rules, sound, world3d
from arcadium.games.skyline_stack import game as sg

from .test_skyline_stack_3d import Recorder, _drop, _open, _until, engine  # noqa: F401 - the engine window, once for these tests too


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.55 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    assert set(rules.HEIGHTS) == set(art3d.LOOKS) == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(life3d.ADRIFT) == set(motion3d.BLOW)
    far = {name for what, _least, _most in sound.FAR.values() for name, _v in what}
    assert set(life3d.FLYERS) <= far, "whoever flies past is seen when they are heard"
    asked = far | set(sound.SOON)
    for name in ("game.py", "view3d.py", "life3d.py"):
        asked |= set(re.findall(r'"(sk_[a-z_]+)"', (Path(sg.__file__).parent / name).read_text()))
    assert asked - set(sound.loops()) == set(sound.SHOTS)
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 6.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


def test_the_notes_climb_a_scale_and_small_things_sound_small():
    notes = [sound.nth(n) for n in range(1, 14)]
    assert notes == sorted(notes) and notes[0] == 1.0 and len(set(notes)) >= 10
    paces = [sound.pace(phase, 2.0) for phase in np.linspace(0, math.pi / 2, 9)]
    assert paces == sorted(paces, reverse=True) and paces[-1] == pytest.approx(0.0, abs=1e-9) and 0.5 < paces[0] <= 1.0
    assert sound.pace(0.0, 1.0) < sound.pace(0.0, 3.0) <= 1.0
    assert sound.bulk((4, 4)) == pytest.approx(1.0) and sound.bulk((4, 1)) < sound.bulk((1, 1)) < sound.bulk((0.2, 0.2)) < 1.5


# ---------------------------------------------------------------- when they are heard, and what the gamepad does
class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.loops, self.plays, self.rumbles = {}, [], []
        monkeypatch.setattr(g.app.audio, "loop", lambda key, make, volume, pan=0.0: self.loops.__setitem__(key, (volume, pan)))
        monkeypatch.setattr(g.app.audio, "play", self._play)
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def _play(self, name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0):
        if name.startswith("sk_"):                                           # (a trophy has a bell of its own)
            self.plays.append((name, volume, pitch, pan))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]

    @property
    def names(self):
        return {p[0] for p in self.plays}

    def clear(self):
        self.loops, self.plays, self.rumbles = {}, [], []


def _play(app, mode="Classic", floors=0, calm=False):
    """A tower in the classic window, with so many whole floors up."""
    app.settings["reduced_motion"] = calm
    app.storage.game("skyline_stack")["seen_help"] = True
    app.launch(by_id("skyline_stack"), mode)
    g = app.current_game
    for n in range(1, floors + 1):
        g.floors.append(sg.Floor([0.0, 0.0], [4.0, 4.0], n))
    if floors:
        g.started, g._birds = True, False
        g._spawn_slab()
        g._frame_camera(1.0)
    g._far_t = 1e9                                          # nothing far off, unless it is what the test is about
    _pass(g, 1.0)                                           # the slab has been brought
    return g


def _pass(g, seconds):
    for _ in range(round(seconds * 60)):
        g.update(1 / 60)


def _let_go(g, off, wait=0.8):
    s = g.slab
    s["phase"], s["spawn"] = math.asin(max(-1.0, min(1.0, off / rules.AMP))), 1.0
    g._place_slab()
    if abs(off) > rules.AMP:
        s["pos"] = g.top.c[s["axis"]] + off
    g.lock = 0.0
    g._drop()
    _pass(g, wait)


def test_a_floor_is_let_go_and_lands_and_the_next_one_comes(app, monkeypatch):
    g = _play(app, floors=2)
    ears = _Ears(g, monkeypatch)
    _let_go(g, 0.0)
    assert len(ears.plays) == 4 and ears.names == {"sk_go", "sk_bolts", "sk_true", "sk_bring"}
    assert ears.rumbles == [pytest.approx(sg.RUMBLE["go"]), pytest.approx([v * 0.76 for v in sg.RUMBLE["bolts"][:2]] + [sg.RUMBLE["bolts"][2]])]
    _let_go(g, 0.0)
    _let_go(g, 0.0)
    notes = [p[2] for p in ears.named("sk_true")]
    assert notes == [sound.nth(n) for n in (1, 2, 3)] and len(ears.named("sk_go")) == 3
    assert not ears.named("sk_grow"), "a whole floor can't grow"
    _let_go(g, 1.0)
    ears.clear()
    for _ in range(rules.GROW_FROM):
        _let_go(g, 0.0)
    assert len(ears.named("sk_grow")) == 1, "a cut one does, once there are enough in a row"


def test_a_cut_is_as_loud_as_it_is_long_and_its_piece_finds_the_square(app, monkeypatch):
    loud, felt = [], []
    for off in (0.3, 1.4):
        g = _play(app, floors=3)
        ears = _Ears(g, monkeypatch)
        _let_go(g, off, 3.0)
        assert ears.names == {"sk_go", "sk_cut", "sk_tumble", "sk_land", "sk_bring", "sk_crash"}
        for name in ("sk_cut", "sk_tumble", "sk_land", "sk_crash"):
            assert len(ears.named(name)) == 1, name
        assert len(ears.rumbles) == 4                                # let go, cut, landed, and far below
        loud.append((ears.named("sk_cut")[0][1], ears.named("sk_tumble")[0][1], ears.named("sk_land")[0][1], ears.named("sk_crash")[0][1]))
        felt.append(ears.rumbles[1][0])
    assert all(a < b <= 1.0 for a, b in zip(*loud, strict=True)) and felt[0] < felt[1]


def test_a_broken_chain_is_only_missed_if_there_was_one(app, monkeypatch):
    for chain, sounds in ((1, 0), (rules.GROW_FROM, 1)):
        g = _play(app, floors=3)
        ears = _Ears(g, monkeypatch)
        for _ in range(chain):
            _let_go(g, 0.0)
        _let_go(g, 0.6)
        assert len(ears.named("sk_slack")) == sounds, chain


def test_heights_tens_and_the_first_floor_are_marked_once(app, monkeypatch):
    g = _play(app)
    ears = _Ears(g, monkeypatch)
    for _ in range(21):
        _let_go(g, 0.0, 0.7)
    assert len(ears.named("sk_pigeons")) == 1, "the pigeons leave with the first floor, for good"
    assert len(ears.named("sk_ten")) == 2 and [p[2] for p in ears.named("sk_height")] == [sound.CHORDS["rooftops"], sound.CHORDS["clouds"]]
    assert set(sound.CHORDS) == set(rules.HEIGHTS) - {"street"}


@pytest.mark.parametrize("calm", [False, True])
def test_the_end_of_a_run(app, monkeypatch, calm):
    g = _play(app, floors=5, calm=calm)
    ears = _Ears(g, monkeypatch)
    _let_go(g, 9.0, 2.2)
    app.settings["reduced_motion"] = False
    assert g.over and len(ears.named("sk_end")) == 1 and not ears.named("sk_missed") and not ears.named("sk_cut")
    assert len(ears.named("sk_down")) == (0 if calm else 1), "there is no way down with reduced motion"
    assert not ears.named("sk_lights"), "nothing is lit in the classic window"
    ears.clear()
    g._sounds(1 / 60)
    assert "sk_fans" not in ears.loops and "sk_rush" not in ears.loops and "sk_air_street" in ears.loops


def test_zen_forgives_a_miss_and_ends_with_every_bell(app, monkeypatch):
    g = _play(app, "Zen", floors=6)
    ears = _Ears(g, monkeypatch)
    _let_go(g, 9.0)
    assert not g.over and len(ears.named("sk_missed")) == 1 and len(ears.named("sk_tumble")) == 1 and not ears.named("sk_end")
    g = _play(app, "Zen", floors=rules.ZEN_FLOORS - 1)
    ears = _Ears(g, monkeypatch)
    _let_go(g, 0.0)
    assert g.over and len(ears.named("sk_top")) == 1 and not ears.named("sk_end")


def test_the_slab_is_loudest_where_you_let_it_go(app, monkeypatch):
    """It is fastest over the middle, so that is where it is heard best; and it is heard from where it is."""
    g = _play(app, floors=25)
    _pass(g, 1.0)
    ears = _Ears(g, monkeypatch)
    heard = []
    s = g.slab
    for phase in np.linspace(-math.pi / 2, math.pi / 2, 21):
        s["phase"] = phase
        g._place_slab()
        ears.clear()
        g._sounds(1 / 60)
        heard.append((ears.loops["sk_rush"][0], ears.loops["sk_rush"][1], ears.loops["sk_fans"][0]))
    rush, pan, fans = np.array(heard).T
    assert rush.argmax() == 10 and rush[10] > 0.1 and rush[0] == pytest.approx(0.0, abs=1e-6) == rush[-1]
    assert (np.diff(rush[:11]) > 0).all() and (np.diff(rush[10:]) < 0).all()
    assert (np.sign(pan[0]) == -np.sign(pan[-1])) and (np.diff(pan) * np.sign(pan[-1]) >= 0).all() and np.abs(pan).max() <= 0.5
    assert np.ptp(fans) < 1e-9


def test_one_height_fades_into_the_next_by_the_same_numbers_as_the_light(app, monkeypatch):
    g = _play(app)
    ears = _Ears(g, monkeypatch)
    for climb in np.arange(0.0, 60.0, 0.5):
        g.cam_ty = (climb + 1.0) * rules.SLAB_H + rules.ABOVE
        ears.clear()
        g._sounds(1 / 60)
        now = world3d.air(climb)
        airs = {k: v for k, (v, _p) in ears.loops.items() if k.startswith("sk_air_")}
        assert set(airs) == {sound.air(k) for k in rules.HEIGHTS if now.share(k) > 0}
        for k in rules.HEIGHTS:
            if now.share(k) > 0:
                assert airs[sound.air(k)] == pytest.approx(sound.BED_LEVEL[k] * math.sqrt(now.share(k)))
        assert len(ears.loops) <= 4 <= LOOP_CHANNELS


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    for key, first in rules.HEIGHTS.items():
        g = _play(app, floors=first + 2)
        ears = _Ears(g, monkeypatch)
        g._far_t = 1.0
        state = random.getstate(), g.sides.getstate()
        for _ in range(60 * 60):
            g._sounds(1 / 60)
        assert ears.names <= {n for n, _v in sound.FAR[key][0]} and 3 <= len(ears.plays) <= 8, key
        assert (random.getstate(), g.sides.getstate()) == state, "nobody else's chance is used"


# ---------------------------------------------------------------- how things move
def test_a_slab_leans_into_its_swing_and_is_level_in_the_middle():
    fast, slow = (rules.omega(n, False) for n in (60, 0))
    off = np.linspace(-1, 1, 41)
    lean = np.array([motion3d.lean(x, fast) for x in off])
    assert lean[20] == 0.0 and np.allclose(lean, -lean[::-1]) and (np.diff(lean) > 0).all()
    assert abs(motion3d.lean(1.0, slow)) < abs(motion3d.lean(1.0, fast)) <= motion3d.TILT + 1e-9
    assert math.degrees(motion3d.TILT) <= 2.0 and motion3d.TILT * rules.START_SIZE / 2 < rules.HOVER / 2, "it never touches the roof"
    for axis, way in ((0, (1, 0, 0)), (1, (0, 0, -1))):                       # on the far side of the middle, its roof faces back
        up = motion3d.tipped(axis, motion3d.lean(1.0, fast))[:3, :3] @ (0, 1, 0)
        assert up @ way < 0


def test_the_tower_gives_and_comes_to_rest_at_any_frame_rate():
    ends = []
    for fps in (30, 60, 144):
        w = motion3d.Sway()
        w.land(1.0)
        path = []
        for _ in range(round(fps * 1.2)):
            w.update(1 / fps)
            path.append(w.at(10, 4, 10))
        ends.append(min(path))
        assert -motion3d.GIVE <= min(path) < -0.03 and abs(path[-1]) < 1e-3 and max(path) < 0.03
    assert np.ptp(ends) < 0.01
    w = motion3d.Sway()
    w.land(1.0)
    w.update(1 / 30)
    shares = [w.at(n, 4, 10) for n in range(12)]
    assert shares[:5] == [0.0] * 5 and all(a > b for a, b in zip(shares[4:10], shares[5:11], strict=True)) and shares[11] == shares[10]
    w.update(1 / 60, calm=True)
    assert w.at(10, 4, 10) == 0.0 and w.lean() == (0.0, 0.0)


def test_the_lights_of_a_new_floor_catch_and_those_of_a_lost_piece_die():
    t = np.linspace(0, 2, 400)
    on, off = (np.array([f(x) for x in t]) for f in (motion3d.woken, motion3d.dying))
    assert on[0] == 1.0 and on.min() < 0.2 and (on[t >= motion3d.WAKE] == 1.0).all() and on.max() <= 1.0
    assert off[0] == 1.0 and (off[t > 1.0] < 0.1).all() and off.min() > 0.0
    for x in (on, off):
        assert (np.diff((x > 0.5).astype(int)) == -1).sum() <= 2, "it flickers, but never strobes"


def test_the_wind_is_stronger_further_up_and_there_is_none_in_space():
    w = motion3d.Sway()
    hard = [math.hypot(*w.wind(first + 2)) for first in rules.HEIGHTS.values()]
    assert hard[0] < hard[1] < hard[3] and hard[4] == 0.0
    w.blow()
    w.update(1.3)
    assert math.hypot(*w.wind(32)) > 1.5 * hard[3]


def test_storeys_that_give_never_part(engine):  # noqa: F811
    g = _open(engine, floors=9)
    v = g.view
    _drop(engine, -0.5)
    _until(engine, lambda: g.top.landed)
    moved = 0.0
    for _ in range(20):
        engine.step(1)
        rec = Recorder()
        v.draw_tower(rec)
        rows = {}
        for name, data, mats, _t in rec.calls:
            if name == "deck":                                                # each storey's roof
                rows[id(data)] = float((np.asarray(mats[0]) @ (0, data.bounds[1][1], 0, 1))[1])
        floors = [f for f in g.floors if f.idx in v.blocks and f.landed]
        for f in floors:
            roof = rows[id(v.blocks[f.idx].meshes["deck"])]
            rest = (f.idx + 1) * rules.SLAB_H
            moved = max(moved, abs(roof - rest))
            if f is not g.top:                                                # the one that lands has its own give as well
                assert abs(roof - rest - v.give(f.idx + 1)) < 0.02, f.idx
    assert moved > 0.02
    engine.step(60)
    assert abs(v.give(len(g.floors))) < 1e-3


def test_the_camera_holds_still_whatever_lands(engine):  # noqa: F811
    g = _open(engine, floors=12)
    v = g.view
    v.look()
    there = v.cam.position, v.cam.target
    g.shake.add(1.0)
    g.kick = -0.4
    v.look()
    assert np.allclose(v.cam.position, there[0]) and np.allclose(v.cam.target, there[1])


def test_the_picture_is_level_when_the_slab_is_over_the_middle(engine):  # noqa: F811
    g = _open(engine, floors=20)
    v, s = g.view, g.slab
    for phase, level in ((0.0, True), (1.2, False), (math.pi, True)):
        s["phase"], s["spawn"] = phase, 1.0
        g._place_slab()
        up = v.hang((0.0, 0.0), 5.0)[:3, 1]
        assert bool(abs(up[1] - 1.0) < 1e-6) is level, phase
    engine.settings["reduced_motion"] = True
    s["phase"] = 1.2
    g._place_slab()
    assert v.hang((0.0, 0.0), 5.0)[1, 1] == 1.0
    engine.settings["reduced_motion"] = False


# ---------------------------------------------------------------- who else is about
def test_people_keep_to_the_pavement_and_walk_the_way_they_face():
    folk = city3d.Walkers(city3d._spots()[2])
    a, b = folk.matrices(40.0), folk.matrices(40.05)
    for m in (a, b, folk.matrices(0.0), folk.matrices(1234.5)):
        off = np.abs(m[:, [0, 2], 3] - folk.block).max(axis=1)
        assert (off > city3d.WALK).all() and (off < city3d.B).all()          # neither in a wall nor on the road
        assert (m[:, 1, 3] >= 0).all() and (m[:, 1, 3] < 0.02).all()
    step = (b - a)[:, [0, 2], 3] / 0.05
    fast = np.linalg.norm(step, axis=1)
    walking = fast > 0.01
    assert 0.7 < walking.mean() < 1.0
    for t in range(0, 300, 5):                                               # and nobody jumps, round a corner either
        far = np.linalg.norm((folk.matrices(t + 0.05) - folk.matrices(t))[:, [0, 2], 3], axis=1)
        assert far.max() < 0.3 * 0.05, t
    ahead = a[:, [0, 2], 2] / np.linalg.norm(a[:, [0, 2], 2], axis=1, keepdims=True)
    along = np.abs((step * ahead).sum(axis=1)[walking] / fast[walking])
    assert np.median(along) > 0.99, "nobody walks sideways"


def _cam(climb):
    return art3d.camera((climb + 1) * rules.SLAB_H)


def test_whoever_flies_past_passes_behind_the_tower():
    for key, (what, _least, _most) in sound.FAR.items():
        climb = rules.HEIGHTS[key] + 4
        cam = _cam(climb)
        view, proj = np.asarray(cam.view(), float), np.asarray(cam.projection(16 / 9), float)
        for name in {n for n, _v in what} & set(life3d.FLYERS):
            for side in (-1, 1):
                life = life3d.Life(3)
                life.heard(name, climb, cam, side)
                life.heard(name, climb, cam, side)
                assert len(life.flight) == 1, "one at a time"
                seen = []
                while life.flight:
                    at = view @ np.array([*life.where(life.flight[0]), 1.0])
                    q = proj @ at
                    seen.append((-at[2], q[0] / q[3], q[1] / q[3]))
                    life.update(1 / 30, climb)
                far, x, y = np.array(seen).T
                assert far.min() > art3d.DISTANCE + 4.0, name                 # further off than any corner of the slab
                assert abs(x[0]) > 1.0 and abs(x[-1]) > 1.0 and np.sign(x[0]) == side, name       # from the side it is heard on, and right through
                assert y.min() > 0.1 and y.max() < 0.95, name                 # over the tower's roof in the picture


def test_lightning_flickers_twice_and_not_more():
    t = np.linspace(0.0, 1.0, 1000)
    k = np.array([life3d.flash(x) for x in t])
    up = (k > 0.5).astype(int)
    assert (np.diff(up) == 1).sum() == 2 and k[0] < 0.05 and (k[t >= life3d.BOLT] == 0).all() and k.max() <= 1.0
    life = life3d.Life(3)
    assert life.lightning() is None
    life.heard("sk_thunder", 24, _cam(24))
    life.update(0.36, 24)
    layer, bright = life.lightning()
    assert layer in (1, 2, 3) and bright > 0.9
    life.update(0.5, 24)
    assert life.lightning() is None


def test_life_thins_out_with_the_particles_setting_and_rests_with_reduced_motion():
    many, few, none = (life3d.Life(4, density) for density in (1.0, 0.4, 0.0))
    assert len(many.birds) == life3d.PIGEONS > len(few.birds) > len(none.birds) == 0
    assert (np.abs(many.birds[:, :2]).max(axis=1) > 2.3).all(), "nobody sits under the first floor"
    many.scatter()
    for _ in range(60 * 5):
        many.update(1 / 60, 2.0)
    assert many.birds is None
    many.scatter()
    calm = life3d.Life(4)
    calm.heard("sk_copter", 10, _cam(10))
    calm.update(1 / 60, 10.0, calm=True)
    assert calm.birds is None and not calm.flight and calm.lightning() is None


def test_life_has_a_chance_of_its_own_and_draws_little():
    state = random.getstate()

    class Bits:
        card = stick = spark = glow = None

    beasts = life3d.Fauna()
    for climb in (0, 5, 8, 12, 17, 22, 28, 34, 45, 60):
        life = life3d.Life(4)
        cam = _cam(climb)
        for name in life3d.FLYERS:
            life.heard(name, climb, cam)
        for _ in range(80):
            life.update(1 / 20, climb)
        rec = _Quiet()
        life.draw(rec, beasts, Bits, cam, climb)
        assert 0 < rec.calls <= 24
        for m in rec.mats:
            assert np.isfinite(m).all()
        rec = _Quiet()
        life.draw(rec, beasts, Bits, cam, climb, calm=True)
        assert rec.calls == 0
    assert random.getstate() == state


class _Quiet:
    """Counts what would be drawn."""

    def __init__(self):
        self.calls, self.mats = 0, []

    def draw(self, _data, _mat, m=None, _tint=None):
        self.calls += 1
        self.mats.append(np.asarray(m, float))

    def draw_instanced(self, _data, mat, mats, tints=None):
        self.calls += 1
        self.mats.append(np.asarray(mats, float))
        assert tints is None or len(tints) == len(mats)
        if getattr(mat, "name", "") == "feathers":
            assert (np.asarray(tints)[:, 3] == 1.0).all(), "nobody can see through a bird"


def test_what_is_heard_is_seen_in_the_engine_window(engine, monkeypatch):  # noqa: F811
    g = _open(engine, floors=11)
    ears = _Ears(g, monkeypatch)
    g._ear = random.Random(4)
    for _ in range(3):
        g._far_t = 0.0
        g._sounds(1 / 60)
        name = ears.plays[-1][0]
        assert name in {n for n, _v in sound.FAR["rooftops"][0]}
        assert [f["what"] for f in g.view.life.flight] == ([name] if name in life3d.FLYERS else [])
        g.view.life.flight = []
    g = _open(engine, floors=24)
    g._ear.choice = lambda _what: ("sk_thunder", 0.3)
    ears.clear()
    g._far_t = 0.0
    g._sounds(1 / 60)
    assert g.view.life.bolt is not None and not ears.plays, "first the light"
    for _ in range(70):
        g._sounds(1 / 60)
    assert len(ears.named("sk_thunder")) == 1, "and then the thunder"


def test_the_pigeons_leave_when_the_first_floor_lands(engine):  # noqa: F811
    g = _open(engine)
    life = g.view.life
    assert len(life.birds) and life.up is None
    _drop(engine, 0.0, 1.0)
    assert life.up is not None and life.up > 0.3
    engine.step(60 * 5)
    assert life.birds is None


def test_light_runs_up_the_finished_tower_once(engine, monkeypatch):  # noqa: F811
    g = _open(engine, floors=14)
    v, ears = g.view, _Ears(g, monkeypatch)
    lit, burst = [], []
    monkeypatch.setattr(type(v.kit.tower), "draw_rings", lambda _kit, _r, rings: lit.append([q[2] for q in rings]))
    real = v.fx3d.topped
    v.fx3d.topped = lambda *a: (burst.append(a), real(*a))
    _drop(engine, 9.0)
    while engine.top is g:
        engine.step(1)
    tops = [max(q) for q in lit if q]
    assert len(tops) > 30 and tops == sorted(tops) or max(np.diff(tops) * -1) < 0.7
    assert min(min(q) for q in lit if q) >= 0.0 and 0.8 * 15 * rules.SLAB_H < max(tops) <= 15 * rules.SLAB_H
    assert len(burst) == 1 and len(ears.named("sk_lights")) == 1


def test_a_calm_picture_has_nothing_that_swings_or_flickers(engine):  # noqa: F811
    g = _open(engine, floors=9, calm=True)
    v = g.view
    _drop(engine, 0.6)
    _until(engine, lambda: g.top.landed)
    for _ in range(12):
        engine.step(1)
        assert v.give(len(g.floors)) == 0.0 and v.r.wind == (0.0, 0.0) == v.r.lean
        rec = Recorder()
        v.draw_tower(rec)
        glass = [t for name, _d, _m, t in rec.calls if name == "glass"]
        assert all(t[:3] == (1.0, 1.0, 1.0) for t in glass if t is not None)
    assert v.life.birds is None
    engine.settings["reduced_motion"] = False
