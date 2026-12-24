"""Marble Garden's feel: every sound is there and clean, each moment is heard, felt and seen once, a garden swings and
settles, grass gets up again, and whoever lives in the gardens means nothing and touches nothing."""

import math
import random
import re
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.core.audio import LOOP_CHANNELS
from arcadium.games.base import by_id
from arcadium.games.marble_tilt import art3d, ground3d, life3d, motion3d, sound
from arcadium.games.marble_tilt import game as mg
from arcadium.games.marble_tilt.levels import COURSES, WORLDS
from arcadium.games.marble_tilt.physics import centre, ground


# ---------------------------------------------------------------- the sounds themselves
def test_the_loops_repeat_without_a_seam():
    for key, make in sound.loops().items():
        x = make(22050)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.55 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    assert {w.lower() for w in WORLDS} == set(art3d.LOOKS) == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(life3d.WINGS) == set(life3d.AIR)
    far = {name for what, _least, _most in sound.FAR.values() for name, _v in what}
    assert set(life3d.FLOCKS) <= far, "birds are seen when they are heard"
    asked = far | set(sound.SOON)
    for name in ("game.py", "view3d.py"):
        asked |= set(re.findall(r'"(mt_\w+)"', (Path(mg.__file__).parent / name).read_text()))
    assert asked - set(sound.loops()) == set(sound.SHOTS)
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 4.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name


def test_gems_climb_a_scale_and_speed_is_loud():
    notes = [sound.nth(n) for n in range(1, 9)]
    assert notes == sorted(notes) and notes[0] == 1.0 and len(set(notes)) >= 6
    paces = [sound.pace(v / 2) for v in range(20)]
    assert paces == sorted(paces) and paces[0] == 0.0 and paces[-1] <= 1.0


# ---------------------------------------------------------------- when they are heard, and what the gamepad does
class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.loops, self.plays, self.rumbles, self.most = {}, [], [], 0
        monkeypatch.setattr(g.app.audio, "loop", lambda key, make, volume, pan=0.0: self.loops.__setitem__(key, (volume, pan)))
        monkeypatch.setattr(g.app.audio, "play", lambda name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0: self.plays.append((name, volume, pitch, pan)))
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]

    def clear(self):
        self.loops, self.plays, self.rumbles = {}, [], []


def _play(app, course, mode="Courses", down=True):
    """A course in the classic window, with the marble on the lawn (``down``)."""
    mg.MarbleGarden._resume = None
    app.storage.game("marble_tilt")["seen_help"] = True
    app.launch(by_id("marble_tilt"), mode)
    g = app.current_game
    g.load_course(course)
    g._far_t = 1e9                                          # nothing far off, unless it is what the test is about
    if down:
        _pass(g, 2.2)
        assert g.phase == "ready" and g.drop_y == 0
    return g


def _pass(g, seconds, lean=(0.0, 0.0), met=None):
    g._read_input = lambda: lean
    for _ in range(round(seconds * 60)):
        g.update(1 / 60)
        if met is not None and met():
            return
    assert met is None, "it never happened"


def _put(g, x, z, vx=0.0, vz=0.0):
    mb = g.marble
    mb.x, mb.z, mb.vx, mb.vz = x, z, vx, vz


def _felt(kind):
    return mg.RUMBLE[kind]


def test_a_course_comes_up_and_the_marble_lands_softer_each_time(app, monkeypatch):
    g = _play(app, 1, down=False)
    ears = _Ears(g, monkeypatch)
    _pass(g, 2.2)
    lands = [p[1] for p in ears.named("mt_land")]
    assert len(ears.named("mt_rise")) == 1 and 2 <= len(lands) <= 4 and lands == sorted(lands, reverse=True) and lands[0] > 0.8
    assert len(ears.rumbles) == len(lands) and ears.rumbles[0] == pytest.approx(_felt("land"))
    ears.clear()
    g._restart_course()
    _pass(g, 2.2)
    assert len(ears.named("mt_back")) == 1 and not ears.named("mt_rise"), "a restart only puts it level"


@pytest.mark.parametrize(("course", "at", "kind"), [(1, (2.5, 5.5), "lawn"), (4, (6.5, 1.0), "water"), (5, (3.5, 0.5), "stone"), (11, (3.5, 8.5), "frost")])
def test_glass_sounds_like_what_it_rolls_on(app, monkeypatch, course, at, kind):
    g = _play(app, course)
    ears = _Ears(g, monkeypatch)
    _put(g, *at, 3.0, 0.0)
    for _ in range(30):                                     # held in place, but rolling
        _put(g, *at, 3.0, 0.0)
        g._sounds(1 / 60)
    ears.clear()
    g._sounds(1 / 60)
    assert {k for k in ears.loops if k.startswith("mt_roll")} == {f"mt_roll_{kind}"}
    slow = ears.loops[f"mt_roll_{kind}"][0]
    _put(g, *at, 7.0, 0.0)
    g._sounds(1 / 60)
    assert ears.loops[f"mt_roll_{kind}"][0] > slow > 0 and ears.loops["mt_hum"][0] > 0
    ears.clear()
    _put(g, *at)
    g._sounds(1 / 60)
    assert not [k for k in ears.loops if k.startswith(("mt_roll", "mt_hum"))], "standing is quiet"


def test_what_it_runs_into_is_heard_and_felt(app, monkeypatch):
    g = _play(app, 1)
    ears = _Ears(g, monkeypatch)
    _put(g, 3.0, 2.5, 6.0, 0.0)                             # the hedge at (4, 2)
    _pass(g, 0.5, met=lambda: g.marble.vx < 0)
    (_n, loud, _p, pan), = ears.named("mt_brush")
    assert not ears.named("mt_tock") and pan < 0 and ears.rumbles[-1][0] > ears.rumbles[-1][1]
    ears.clear()
    _put(g, 1.2, 5.5, -3.0, 0.0)                            # the wall, slowly
    _pass(g, 1.0, met=lambda: g.marble.vx > 0)
    (_n, soft, _p, pan), = ears.named("mt_tock")
    assert soft < loud and pan < -0.3 and ears.rumbles[-1][1] > ears.rumbles[-1][0], "stone rattles, a hedge thuds"


def test_a_toadstool_is_one_sound_and_not_a_wall_as_well(app, monkeypatch):
    g = _play(app, 3)
    ears = _Ears(g, monkeypatch)
    b = g.marble.bumpers[0]
    _put(g, b.x - 1.0, b.z, 5.0, 0.0)
    _pass(g, 0.6, met=lambda: b.hit > 0)
    assert len(ears.named("mt_boing")) == 1 and not ears.named("mt_tock") and not ears.named("mt_brush") and ears.rumbles == [_felt("bump")]


def test_moments_are_heard_once_and_felt(app, monkeypatch):
    g = _play(app, 7)
    ears = _Ears(g, monkeypatch)
    c = g.course
    for n, cell in enumerate(sorted(c.gems)):
        g.marble.grace = 0.0
        _put(g, *centre(cell))
        g.update(1 / 60)
        assert len(ears.named("mt_gem")) == n + 1
    assert [p[2] for p in ears.named("mt_gem")] == [sound.nth(n + 1) for n in range(len(c.gems))] and not ears.named("mt_all")
    _pass(g, 0.5)
    assert len(ears.named("mt_all")) == 1, "the last one, a moment later"
    ears.clear()
    flag = sorted(c.flags)[0]
    _put(g, *centre(flag))
    _pass(g, 0.2)
    assert len(ears.named("mt_flag")) == 1 and _felt("flag") in ears.rumbles
    ears.clear()
    hole = next(h for h in sorted(c.holes) if all((h[0] + dx, h[1] + dz) in c.holes for dx in (-1, 0, 1) for dz in (-1, 0, 1)))
    g.marble.grace = 0.0
    _put(g, *centre(hole))
    _pass(g, 2.5)
    assert len(ears.named("mt_fall")) == len(ears.named("mt_back")) == 1 and _felt("fall") in ears.rumbles


def test_water_splashes_a_stream_is_near_and_a_plate_sings(app, monkeypatch):
    g = _play(app, 4)
    ears = _Ears(g, monkeypatch)
    _put(g, 4.2, 0.6, 5.0, 0.0)
    _pass(g, 0.6, lean=(1.0, 0.0))
    assert len(ears.named("mt_splash")) == 1 and _felt("splash") in ears.rumbles
    near = ears.loops["mt_stream"][0]
    g.course.ramps, kept = {q: d for q, d in g.course.ramps.items() if q[1] > 5}, g.course.ramps
    try:
        _put(g, 15.0, 0.6)
        g._sounds(1 / 60)
        assert ears.loops["mt_stream"][0] < near * 0.5
    finally:
        g.course.ramps = kept
    g = _play(app, 5)
    ears = _Ears(g, monkeypatch)
    g.marble.pad_cd = 0.0
    _put(g, 2.6, 0.5, 3.0, 0.0)
    _pass(g, 0.4)
    assert len(ears.named("mt_plate")) == 1 and _felt("plate") in ears.rumbles and not ears.named("mt_rim"), "one sound for a plate"


def test_the_last_seconds_tick_and_beat(app, monkeypatch):
    g = _play(app, 0)
    ears = _Ears(g, monkeypatch)
    g.phase, g.time_left = "run", 10.4
    _pass(g, 12.0, met=lambda: g.phase == "lose")
    assert len(ears.named("mt_tick")) == 10 and len({p[2] for p in ears.named("mt_tick")}) == 2, "tick, tock"
    beats = [r[0] for r in ears.rumbles if r[2] == _felt("beat")[2]]
    assert len(beats) == 5 and beats == sorted(beats), "harder and harder"
    assert len(ears.named("mt_over")) == 1 and ears.rumbles[-1] == _felt("over")


def test_home_is_a_rattle_and_then_a_fanfare(app, monkeypatch):
    g = _play(app, 0)
    ears = _Ears(g, monkeypatch)
    _put(g, *centre(g.course.exit))
    _pass(g, 0.5, met=lambda: g.phase == "win")
    assert len(ears.named("mt_cup")) == 1 and not ears.named("mt_home") and ears.rumbles[-1] == _felt("home")
    _pass(g, 0.5)
    assert len(ears.named("mt_home")) == 1


def test_swinging_the_garden_over_rustles_and_holding_it_does_not(app, monkeypatch):
    g = _play(app, 2)
    ears = _Ears(g, monkeypatch)
    _pass(g, 0.4, lean=(0.3, 0.0))
    assert not ears.named("mt_swish"), "a gentle hand is quiet"
    _pass(g, 1.0, lean=(-1.0, 0.0))
    ears.clear()
    _put(g, 2.0, 1.0)
    _pass(g, 0.3, lean=(1.0, 0.0))
    assert ears.named("mt_swish")
    _pass(g, 0.7, lean=(1.0, 0.0))
    assert len(ears.named("mt_creak")) == 1
    ears.clear()
    g._sounds(1 / 60)
    assert not ears.named("mt_swish") and not ears.named("mt_creak")


def test_leaves_crackle_only_in_the_orchard(app, monkeypatch):
    for course, crackles in ((6, True), (0, False)):
        g = _play(app, course)
        ears = _Ears(g, monkeypatch)
        for _ in range(180):
            _put(g, 2.5, 4.5, 4.0, 0.0)
            g._sounds(1 / 60)
        assert bool(ears.named("mt_litter")) == crackles
        app.back_to_hub()


def test_a_garden_fades_into_the_next_and_there_is_always_room_for_every_loop(app, monkeypatch):
    g = _play(app, 2)
    ears = _Ears(g, monkeypatch)
    g._sounds(1 / 60)
    assert ears.loops["mt_air_meadow"][0] == pytest.approx(sound.BED_LEVEL["meadow"])
    g.load_course(4)
    _put(g, 6.5, 1.0, 6.0, 0.0)
    g._under = {"lawn": 1.0}
    ears.clear()
    g._sounds(1 / 60)
    assert {"mt_air_meadow", "mt_air_dusk", "mt_stream"} <= set(ears.loops) and len(ears.loops) <= LOOP_CHANNELS
    for _ in range(20):
        g._sounds(0.1)
    ears.clear()
    g._sounds(0.1)
    assert "mt_air_meadow" not in ears.loops and ears.loops["mt_air_dusk"][0] == pytest.approx(sound.BED_LEVEL["dusk"])


@pytest.mark.parametrize("course", [4, 6, 11])
def test_no_run_asks_for_more_loops_than_there_are(app, monkeypatch, course):
    g = _play(app, course, down=False)
    ears = _Ears(g, monkeypatch)
    rng = random.Random(3)
    for k in range(60 * 25):
        if k % 30 == 0:
            lean = (rng.uniform(-1, 1), rng.uniform(-1, 1))
            g._read_input = lambda lean=lean: lean
        ears.loops = {}
        g.update(1 / 60)
        assert len(ears.loops) <= LOOP_CHANNELS and all(0.0 < v <= 1.0 and abs(p) <= 0.5 for v, p in ears.loops.values())
        if g.over:
            break


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    g = _play(app, 0)
    ears = _Ears(g, monkeypatch)
    g._far_t = 1.0
    state = random.getstate()
    for _ in range(60 * 90):
        g._sounds(1 / 60)
    assert {p[0] for p in ears.plays} <= {n for n, _v in sound.FAR["meadow"][0]} and 5 <= len(ears.plays) <= 14
    assert random.getstate() == state, "nobody else's chance is used"


def test_the_course_select_has_the_air_of_the_garden_you_look_at(app, monkeypatch):
    mg.MarbleGarden._resume = None
    app.storage.game("marble_tilt")["seen_help"] = True
    app.launch(by_id("marble_tilt"), "Courses")
    g = app.current_game
    ears = _Ears(g, monkeypatch)
    g.sel = next(i for i, c in enumerate(COURSES) if WORLDS[c.world] == "Aurora")
    for _ in range(30):
        g._sounds(0.1)
    ears.clear()
    g._sounds(0.1)
    assert [k for k in ears.loops if k.startswith("mt_air")] == ["mt_air_aurora"] and not [k for k in ears.loops if "roll" in k]
    g._start_selected()
    assert len(ears.named("mt_gate")) == 1 and ears.rumbles == [_felt("locked")], "and it is locked"


# ---------------------------------------------------------------- how a garden swings
def test_a_garden_runs_on_and_settles_and_never_goes_far():
    for steps in (30, 60, 144):                             # at any frame rate
        s, most, whip, out = motion3d.Swing(), 0.0, 0.0, 0.0
        s.update(1 / steps, (0.0, 0.0))
        lean = 0.0
        for k in range(steps * 5):
            to = 1.0 if (k // steps) % 2 else -1.0          # over and back, as hard as it goes
            lean += (to - lean) * min(1.0, 8.5 / steps)
            s.update(1 / steps, (lean, 0.0))
            if k % steps == 0:
                s.knock(1.0, 0.0, 1.0)
                s.drop(1.0)
            most, whip = max(most, abs(s.lean()[0])), max(whip, abs(s.bend()[0]))
            out = max(out, *(abs(v) for v in s.place(0.0)))
        assert 0.03 < most <= motion3d.RUN_ON and 0.12 < whip <= motion3d.WHIP and 0.02 < out <= motion3d.GIVE, steps
        for _ in range(steps * 3):
            s.update(1 / steps, (lean, 0.0))
        assert max(abs(v) for v in (*s.lean(), *s.bend(), *s.place(0.0))) < 0.004, "and then it hangs still"


def test_a_toadstool_goes_flat_springs_up_and_comes_to_rest():
    s = motion3d.Swing()
    s.bounce(2, 1.0, 0.0)
    flat = []
    for _ in range(90):
        s.update(1 / 60, (0.0, 0.0))
        flat.append(s.stool(2)[0])
    assert 0.6 < max(flat) <= 1.0 and -0.5 <= min(flat) < -0.2 and s.stool(2)[0] == 0.0 and not s.stools
    s.bounce(2, 1.0, 0.0)
    s.update(1 / 60, (0.0, 0.0), calm=True)
    assert s.stool(2) == (0.0, (0.0, 0.0)) and s.lean() == (0.0, 0.0) and s.bend() == (0.0, 0.0), "nothing moves with reduced motion"


def test_the_marble_goes_round_in_the_cup_and_lies_still():
    far = [math.hypot(*motion3d.rattle(k / 60)) for k in range(180)]
    assert far[0] < 0.005 and 0.02 < max(far) < 0.06, "it stays in the bowl"
    assert far[-1] < 1e-4


# ---------------------------------------------------------------- the track in the grass
def test_grass_is_pressed_where_the_marble_was_and_gets_up_again():
    c = COURSES[4]
    trail = motion3d.Trail(None, c, lasts=3.0)
    trail.roll((1.5 - c.w / 2, 0.5 - c.h / 2), (4.5 - c.w / 2, 0.5 - c.h / 2))
    j, n = trail.FINE // 2, trail.FINE
    assert trail.down[j, 3 * n] == 1.0 and trail.down[j, 5 * n + 5] == 0.0 and trail.down[int(1.4 * n), 3 * n] == 0.0
    assert trail.way[j, 3 * n] == pytest.approx((1.0, 0.0)), "it lies the way the marble went"
    x, y, w, h = trail.place
    assert (x, y, w, h) == (-c.w / 2, -c.h / 2, c.w, c.h) and trail.picture().shape == (c.h * n, c.w * n, 4)
    trail.update(1.5)
    assert trail.down[j, 3 * n] == pytest.approx(0.5) and trail.shading()[j, 3 * n, 3] == pytest.approx(127, abs=1)
    trail.update(1.6)
    assert not trail.down.any()


@pytest.mark.parametrize("i", range(len(COURSES)))
def test_nothing_is_pressed_but_the_lawn(i):
    c = COURSES[i]
    n = motion3d.Trail.FINE
    soft = motion3d.soft_ground(c, n)
    for x, z in [*c.holes, *c.ramps]:
        assert not soft[z * n:(z + 1) * n, x * n:(x + 1) * n].any()
    rng = random.Random(i)
    for _ in range(300):
        j, k = rng.randrange(c.h * n), rng.randrange(c.w * n)
        x, z = (k + 0.5) / n, (j + 0.5) / n
        if (int(x), int(z)) not in c.holes:
            assert soft[j, k] == (ground(c, x, z) == "lawn")


def test_a_landing_blows_the_grass_outwards():
    trail = motion3d.Trail(None, COURSES[1], lasts=3.0)
    trail.stamp(0.0, 0.0, 1.5, 0.8)
    n = trail.FINE
    mid = trail.down.shape[0] // 2
    row, at = trail.down[mid], trail.down.shape[1] // 2
    assert row.max() <= 0.8 and row[at + n // 2] > 0.5 and row[at + 2 * n] == 0.0
    assert trail.way[mid, at + n // 2, 0] > 0.3 and trail.way[mid, at - n // 2, 0] < -0.3


# ---------------------------------------------------------------- who lives there
def _garden(i):
    c = COURSES[i]
    return SimpleNamespace(course=c, look=art3d.LOOKS[WORLDS[c.world].lower()], plan=ground3d.Plan(c))


def test_nobody_in_the_gardens_looks_like_something_that_counts():
    for n, colours in life3d.WINGS.values():
        assert n <= 5 and all((max(c) - min(c)) / max(c) < 0.45 for c in colours), "pale or dull: nothing that counts is"
    for key, (colours, _many, size, *_rest) in life3d.AIR.items():
        known = {c for c, *_n in art3d.LOOKS[key].bits} | {c for some, _n in (art3d.LOOKS[key].litter,) for c in some} if art3d.LOOKS[key].litter else {c for c, *_n in art3d.LOOKS[key].bits}
        assert size < 0.12, "specks beside a marble of 58 cm"
        for c in colours:
            near = min((math.dist(c, k) for k in known), default=999)
            assert near < 60 or min(c) > 190, f"{key}: what comes down is what lies about, or white"


@pytest.mark.parametrize("i", [0, 5, 7, 9, 11])
def test_butterflies_sit_off_the_lawn_and_get_out_of_the_way(i):
    plot, life = _garden(i), life3d.Life(4)
    life.clear(plot)
    c, plan = plot.course, plot.plan
    for x, y, z in life.perches:
        cell = (int(x + plan.W / 2), int(z + plan.H / 2))
        on = abs(x) < plan.W / 2 and abs(z) < plan.H / 2
        assert (cell in c.walls and y > ground3d.HEDGE_H) if on else y > ground3d.KERB_H
    if not life.folk:
        return
    b = life.folk[0]
    b["at"] = b["goal"] = life.perches[0].copy()
    b["rest"] = 5.0
    marble = (b["at"][0] + 0.5, b["at"][2] + 0.3)
    for _ in range(90):
        life.update(1 / 60, marble)
    assert math.hypot(b["at"][0] - marble[0], b["at"][2] - marble[1]) > life3d.SHY, "it is off"
    for _ in range(60 * 60):
        life.update(1 / 60, None)
        assert abs(b["at"][0]) < plan.W / 2 + 2 and abs(b["at"][2]) < plan.H / 2 + 2 and 0.1 < b["at"][1] < 2.5
    assert np.isfinite(b["at"]).all()


def test_life_thins_out_with_the_particles_setting_and_rests_with_reduced_motion():
    counts = []
    for density in (1.0, 0.4, 0.0):
        life = life3d.Life(4, density)
        life.clear(_garden(11))
        for _ in range(60 * 8):
            life.update(1 / 60)
        counts.append(len(life.air.alive))
        assert life.air.pos[life.air.alive][:, 1].min(initial=1.0) >= 0.05 - 1e-9, "snow lies on the lawn, not in it"
    assert counts[0] > counts[1] > counts[2] == 0
    life = life3d.Life(4)
    life.clear(_garden(5))
    life.passing("mt_gull")
    assert 3 <= len(life.flock) <= 5
    life.passing("mt_gull")
    life.passing("mt_buoy")
    assert len(life.flock) <= 5, "one flock at a time, and buoys don't fly"
    for _ in range(60 * 9):
        life.update(1 / 60)
    assert not life.flock
    life.passing("mt_gull")
    life.update(1 / 60, None, calm=True)
    assert not life.flock and not len(life.air.alive)


def test_life_has_a_chance_of_its_own():
    state = random.getstate()
    life = life3d.Life(4)
    for i in range(len(COURSES)):
        life.clear(_garden(i))
        life.passing("mt_geese")
        for _ in range(60):
            life.update(1 / 60, (0.0, 0.0))
    assert random.getstate() == state
