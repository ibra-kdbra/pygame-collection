"""Astro Drift's art for the engine remake: rocks, ships and saucers as big as the rules say they are, a sky that shows what is about to
come round before it does, and places in which nothing that can hurt you is hard to see."""

import math
import random
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.config import HEIGHT, WIDTH
from arcadium.engine import math3d as m3
from arcadium.engine import mesh
from arcadium.games.astro_drift import art3d as a
from arcadium.games.astro_drift import cast3d as cs
from arcadium.games.astro_drift import field3d as fd
from arcadium.games.astro_drift import game as g
from arcadium.games.astro_drift import rocks3d as rk
from arcadium.games.astro_drift import shapes as classic
from arcadium.games.astro_drift import sky3d as sk
from arcadium.games.astro_drift import worlds3d as wd

ASPECTS = (16 / 9, 16 / 10, 4 / 3, 5 / 4, 21 / 9, 32 / 9, 1.0, 9 / 16)
ROCKS = [(size, i) for size, n in enumerate(rk.SHAPES) for i in range(n)]


class Recorder:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.calls = []

    def draw(self, data, mat, m=None, tint=(1, 1, 1, 1)):
        self.calls.append((mat.name, data, np.array([m3.identity() if m is None else m]), np.array([tint])))

    def draw_instanced(self, data, mat, mats, tints=None):
        assert tints is None or len(tints) == len(mats)
        assert np.isfinite(mats).all()
        self.calls.append((mat.name, data, np.asarray(mats), tints))

    def named(self, name):
        """[(where in the game's pixels, light)] of everything drawn in a material."""
        out = []
        for n, _d, m, t in self.calls:
            if n == name:
                out += [(fd.back(q[0, 3], q[2, 3]), float(np.max(k[:3]))) for q, k in zip(m, t, strict=True)]
        return out


@pytest.fixture(scope="module")
def cast():
    return cs.Cast(None, a.LOOKS["rings"])


def _state(**kw):
    """What of a game the picture reads."""
    base = dict(rocks=[], saucers=[], bullets=[], ebullets=[], alive=False, sx=640.0, sy=360.0, sang=0.0, invuln=0.0, thrusting=False)
    return SimpleNamespace(**{**base, **kw})


def _rock(size, x=640.0, y=360.0, seed=1):
    return g.Rock(x, y, 0.0, 0.0, size, random.Random(seed))


def _saucer(big, x=640.0, y=360.0):
    s = g.Saucer(big, True, y)
    s.x, s.t = x, 1.0
    return s


def _sound(data):
    p, n, idx = data.positions, data.normals, data.indices
    assert len(idx) and len(idx) % 3 == 0 and idx.max() < len(p)
    assert np.isfinite(p).all() and np.isfinite(data.uvs).all()
    assert np.abs(np.linalg.norm(n, axis=1) - 1).max() < 1e-3
    tri = idx.reshape(-1, 3)
    q = p[tri].astype(float)
    turned = (np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * n[tri].mean(axis=1)).sum(axis=1)
    assert -turned[turned < 0].sum() < 0.004 * np.abs(turned).sum()                           # none is inside out


# ---------------------------------------------------------------------------- shapes
def test_every_shape_is_sound():
    for parts in (cs.tug(), cs.big_saucer(), cs.small_saucer()):
        for data in parts.values():
            _sound(data)
    for size, i in ROCKS:
        for data in rk.rock(size, i):
            _sound(data)


def _reach(parts):
    return max(float(np.hypot(d.positions[:, 0], d.positions[:, 2]).max()) for d in parts) * fd.METRE


def test_ships_are_as_big_as_the_classic_ones():
    """What looks the same must hit the same."""
    points = np.concatenate([d.positions for d in cs.tug().values()]) * fd.METRE
    old = np.array(classic.SHIP_PTS)
    assert points[:, 0].max() == pytest.approx(old[:, 0].max(), abs=1.0) and points[:, 0].min() == pytest.approx(old[:, 0].min(), abs=1.5)
    assert np.abs(points[:, 2]).max() == pytest.approx(old[:, 1].max(), abs=1.0)
    for big, parts in ((True, cs.big_saucer()), (False, cs.small_saucer())):
        assert _reach(parts.values()) == pytest.approx(_saucer(big).r, abs=0.5)


@pytest.mark.parametrize(("size", "i"), ROCKS)
def test_a_rock_reaches_as_far_as_the_rules_say(size, i):
    """Whichever way it has tumbled, its outline is on average as far out as the circle that is hit, and nothing sticks far out of it."""
    points = np.concatenate([d.positions for d in rk.rock(size, i)])
    far = np.linalg.norm(points, axis=1)
    assert far.max() < 1.34 and np.mean(far > 1.16) < 0.12                                    # corners, but no spikes
    rng = np.random.default_rng(size * 9 + i)
    sides = []
    for _ in range(12):
        turn = m3.quat_matrix((q := rng.normal(size=4)) / np.linalg.norm(q))[:3, :3]
        p = points @ turn.T
        t = np.linspace(0, math.tau, 48, endpoint=False)
        sides.append((p[:, [0, 2]] @ np.stack([np.cos(t), np.sin(t)])).max(axis=0).mean())    # (how far it reaches each way)
    assert 0.90 < np.mean(sides) < 1.10


def _saw(size, which) -> float:
    """How much longer the lip of a hollow is than a smooth line along it: 1 for a clean break."""
    crust = rk.rock(size, which)[0]
    p = np.round(crust.positions, 5)
    points, name = np.unique(p, axis=0, return_inverse=True)
    tri = name.reshape(-1)[np.asarray(crust.indices).reshape(-1, 3)]
    edges = np.sort(np.concatenate([tri[:, (0, 1)], tri[:, (1, 2)], tri[:, (2, 0)]]), axis=1)
    lip, times = np.unique(edges, axis=0, return_counts=True)
    lip = lip[(times == 1) & (lip[:, 0] != lip[:, 1])]
    beside = {}
    for one, two in lip:
        beside.setdefault(one, []).append(two)
        beside.setdefault(two, []).append(one)
    long = np.linalg.norm(points[lip[:, 0]] - points[lip[:, 1]], axis=1).sum()
    soft = points.astype(float).copy()
    for _ in range(3):                               # (each point goes half-way to the middle of its neighbours)
        soft = np.array([(q + np.mean([soft[n] for n in beside[i]], axis=0)) / 2 if len(beside.get(i, ())) == 2 else q for i, q in enumerate(soft)])
    return long / np.linalg.norm(soft[lip[:, 0]] - soft[lip[:, 1]], axis=1).sum()


@pytest.mark.parametrize("size", [0, 1])
def test_a_rock_breaks_along_a_clean_line(size):
    saws = [_saw(size, which) for which in range(rk.SHAPES[size])]
    assert max(saws) < 1.10, saws


def test_points_go_to_the_line_and_nothing_turns_over():
    p, tri = mesh.icosphere(3)
    over, all_ = p[:, 1] - 0.31, np.ones(len(p), bool)
    q, went = rk._to_the_line(p, tri, over, all_)
    assert went.any() and np.abs(q[went][:, 1] - 0.31).max() < 0.02 and np.allclose(q[~went], p[~went], atol=1e-6)
    side = np.where(went, 0, np.sign(over))[tri]
    assert not ((side > 0).any(axis=1) & (side < 0).any(axis=1)).any()                        # no side is on both sides of it any more
    n = np.cross(q[tri[:, 1]] - q[tri[:, 0]], q[tri[:, 2]] - q[tri[:, 0]])
    assert ((n * p[tri].mean(axis=1)).sum(axis=1) > -1e-6).all()
    assert not rk._to_the_line(p, tri, over, ~all_)[1].any()


def test_the_smaller_a_rock_the_more_of_it_shines():
    """How large it is can be told by its colour as well, as it always could."""
    def area(data):
        q = data.positions[data.indices.reshape(-1, 3)]
        return np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1).sum() / 2

    share = []
    for size, n in enumerate(rk.SHAPES):
        both = [[area(d) for d in rk.rock(size, i)] for i in range(n)]
        share.append([h / (c + h) for c, h in both])
    assert max(share[0]) < min(share[1]) and max(share[1]) < min(share[2])
    assert min(share[0]) > 0.02 and np.mean(share[2]) > 0.75


def test_shapes_and_pictures_are_the_same_every_time():
    for size, i in ((0, 1), (1, 2), (2, 3)):
        one, two = rk.rock(size, i), rk.rock.__wrapped__(size, i)
        assert all(np.array_equal(p.positions, q.positions) and np.array_equal(p.uvs, q.uvs) for p, q in zip(one, two, strict=True))
    assert not np.array_equal(rk.rock(0, 0)[0].positions[:40], rk.rock(0, 1)[0].positions[:40])
    for kind in wd.WORLDS:
        one, two = wd.WORLDS[kind](), wd.WORLDS[kind]()
        assert np.array_equal(one.planet["ramp"], two.planet["ramp"]) and one.gas == two.gas and one.star == two.star
        assert wd.place(SimpleNamespace(kind=kind)) is wd.place(SimpleNamespace(kind=kind))   # (what is painted from it is kept by it)
    with pytest.raises(KeyError):
        wd.place(SimpleNamespace(kind="flat"))


# ---------------------------------------------------------------------------- the worlds
@pytest.mark.parametrize("key", list(a.LOOKS))
def test_a_world_is_all_there(key):
    """Its colours are colours, its gas has light in it, and its far sun is in the picture, beside the world and not behind it."""
    sky = sk.Sky(a.LOOKS[key])
    ramp = np.asarray(sky.place.planet["ramp"])
    assert np.isfinite(ramp).all() and ramp.min() >= 0
    assert max(max(c) for c in sky.place.gas.colours) > 0
    star = sky.star()
    assert (star is None) == (key == "home")                                                  # (at home it is the sun itself that comes up)
    if star is not None:
        (x, y), _light, _size = sky.place.star
        world = a.LOOKS[key].world
        assert abs(x) < 16 / 9 and abs(y) < 1 and math.dist((x, y), world.at) > world.size * 1.02
        assert sky.star(light=0.0) is None


def test_five_places_that_cannot_be_taken_for_each_other():
    looks = list(a.LOOKS.values())
    assert len({k.world.kind for k in looks}) == len({k.name for k in looks}) == 5
    tone = [np.mean([c for _t, c in k.stops], axis=0) * 0.4 + np.array(k.heart[0][1]) * 0.6 for k in looks]
    air = [255 * np.array(wd.place(k.world).planet["air"]) ** (1 / 2.2) for k in looks]
    for i in range(5):
        for j in range(i):
            assert np.linalg.norm(tone[i] - tone[j]) + np.linalg.norm(air[i] - air[j]) > 90, (looks[i].name, looks[j].name)


def test_three_waves_in_every_place_and_then_round_again():
    assert [a.place_of(n) for n in range(1, 13)] == [p for p in a.PLACES for _ in range(3)]
    assert a.place_of(13) == a.place_of(1) and a.place_of(0) == a.place_of(1)
    assert {a.place_of(n, zen=True) for n in range(1, 30)} == {"home"} and "home" not in a.PLACES


def test_zens_three_minutes_are_one_sunrise():
    look = a.LOOKS["home"]
    suns = [a.sun_of(look, day) for day in np.linspace(0, 1, 13)]
    heights = [s[0][1] for s in suns]
    assert heights == sorted(heights) and heights[0] < 0.3 and heights[-1] > 0.65
    red = [s[1][0] / s[1][2] for s in suns]
    assert (np.diff(red) < 1e-4).all() and red[0] > 2 * red[-1]                           # red at first, white at the end
    assert all(np.linalg.norm(s[0]) == pytest.approx(1) for s in suns)
    assert np.allclose(a.sun_of(look, -1)[0], suns[0][0]) and np.allclose(a.sun_of(look, 2)[0], suns[-1][0])


def test_the_world_keeps_its_place_in_the_picture_whatever_the_window():
    """It hangs far below, so a shake of the camera hardly moves it, and it is where its look says."""
    for look in a.LOOKS.values():
        middle, radius = sk.measures(look.world)
        cam = a.camera(16 / 9)
        assert (middle - np.array(cam.position)) @ a.DOWN - radius > 200                      # never through the field
        spots = []
        for sway in ((0.0, 0.0), (0.4, 0.4)):
            cam = a.camera(16 / 9, sway)
            q = cam.projection(16 / 9) @ cam.view() @ np.append(middle, 1.0)
            f = cam.projection(16 / 9) @ cam.view() @ np.array((0, 0, 0, 1.0))
            spots.append((q[:2] / q[3], f[:2] / f[3]))
        moved = [np.linalg.norm(p - q) for p, q in zip(*spots, strict=True)]
        assert moved[0] < 0.2 * moved[1]


def test_the_ring_is_seen_from_above_and_goes_round_its_world():
    world = a.LOOKS["rings"].world
    axes = np.asarray(sk.axis_of(world))
    assert np.allclose(axes @ axes.T, np.eye(3), atol=1e-6)
    assert 0.2 < abs(axes[:, 1] @ a.DOWN) < 0.9                                               # neither edge-on nor flat to the eye
    planet = sk.Sky(a.LOOKS["rings"]).planet
    assert planet.ring[:2] == pytest.approx(world.ring) and 1.0 < world.ring[0] < world.ring[1]


# ---------------------------------------------------------------------------- the field and its edge
@pytest.mark.parametrize("aspect", ASPECTS)
def test_the_whole_field_is_in_the_picture_and_a_strip_beyond_it(aspect):
    left, top, right, bottom = a.window(a.camera(aspect), aspect)
    assert left < -20 and top < -20 and right > WIDTH + 20 and bottom > HEIGHT + 20
    for x, y in ((0, 0), (WIDTH, 0), (0, HEIGHT), (WIDTH, HEIGHT)):
        u, v = a.on_screen(a.camera(aspect), aspect, x, y)
        assert 0.01 < u < 0.99 and 0.01 < v < 0.99


@pytest.mark.parametrize("aspect", ASPECTS)
def test_the_pointer_finds_the_place_it_points_at(aspect):
    cam = a.camera(aspect, (0.2, -0.1))
    for x, y in ((0, 0), (640, 360), (1280, 720), (77, 512), (1111, 33)):
        u, v = a.on_screen(cam, aspect, x, y)
        assert a.aim(cam, aspect, u, v) == pytest.approx((x, y), abs=0.05)


def test_a_circle_stays_nearly_round():
    """The camera leans for the depth of it, and no further than a rock can still be told by its size."""
    cam = a.camera(16 / 9)
    for y in (60, 360, 660):
        wide = (a.on_screen(cam, 16 / 9, 690, y)[0] - a.on_screen(cam, 16 / 9, 590, y)[0]) * 16 / 9
        high = a.on_screen(cam, 16 / 9, 640, y + 50)[1] - a.on_screen(cam, 16 / 9, 640, y - 50)[1]
        assert 0.75 < high / wide < 1.0


def test_places_and_pixels_are_the_same_thing():
    x, y = np.array([0.0, 640, 1280, -90]), np.array([0.0, 360, 720, 800])
    assert np.allclose(fd.back(*fd.place(x, y)), (x, y))
    assert fd.place(640, 360) == (0.0, 0.0) and fd.W == 32 and fd.D == 18


def test_whatever_can_touch_you_is_in_full_light():
    """Past the edge things go dark, but only where they cannot reach the field any more."""
    assert max(classic.ROCK_RADIUS) <= fd.SURE and fd.light(640, 360) == 1
    out = np.array([fd.light(-d, 300) for d in range(0, 400, 4)])
    assert (np.diff(out) <= 1e-12).all() and out[0] == 1 and out[-1] == pytest.approx(fd.FAR)
    assert fd.light(-max(classic.ROCK_RADIUS), 300) == 1 and fd.light(WIDTH + 40, HEIGHT + 20) == 1


def test_everything_is_shown_wherever_the_sky_repeats_it():
    view = (-100, -60, 1380, 780)
    which, x, y, light = fd.copies([5.0, 640.0], [360.0, 360.0], [46.0, 46.0], view)
    spots = sorted(zip(which.tolist(), x.tolist(), y.tolist(), strict=True))
    assert spots == [(0, 5.0, 360.0), (0, 1285.0, 360.0), (1, 640.0, 360.0)]                   # one near the left edge is also just past the right one
    assert light[(which == 0) & (x > 1000)] == 1
    which, x, _y, _l = fd.copies([5.0], [5.0], [46.0], view)
    assert len(x) == 4                                                                        # in a corner, at all four
    which, x, _y, _l = fd.copies([5.0], [5.0], [24.0], view, sideways=False)
    assert x.tolist() == [5.0, 5.0]                                                           # a saucer leaves at the side for good
    which, x, y, _l = fd.copies([-400.0], [300.0], [10.0], view)
    assert (x[0], y[0]) == (-400.0, 300.0)                                                    # and the thing itself always comes first


@pytest.mark.parametrize("aspect", ASPECTS)
def test_nothing_jumps_when_it_goes_round_the_edge(aspect):
    """Just before and just after a thing crosses, the picture is the same: the same places, in the same light."""
    view = a.window(a.camera(aspect), aspect)
    for before, after in (((1279.99, 300.0), (0.01, 300.0)), ((500.0, 719.99), (500.0, 0.01)), ((0.01, 0.01), (1279.99, 719.99))):
        seen = []
        for x, y in (before, after):
            _w, px, py, light = fd.copies(x, y, 46.0, view)
            seen.append(sorted(zip(px.round().tolist(), py.round().tolist(), light.round(2).tolist(), strict=True)))
        assert seen[0] == seen[1]


def test_what_is_about_to_come_round_is_seen_before_it_does():
    """At the slowest a rock drifts and the fastest, there is time to see it: it is in the picture before its edge touches the field."""
    view = a.window(a.camera(16 / 9), 16 / 9)
    assert min(-view[0], view[2] - WIDTH) > 2 * 46 and min(-view[1], view[3] - HEIGHT) > 46


def test_the_lamps_of_the_edge_light_up_beside_what_comes_through():
    places, across = sk.lamps_of_the_edge()
    assert across.sum() == 2 * WIDTH / sk.STEP and (~across).sum() == 2 * HEIGHT / sk.STEP
    assert not sk.warning(places, [], [], []).any() and not sk.warning(places, [640], [360], [46]).any()
    on = sk.warning(places, [1260.0], [360.0], [46.0])
    hot = places[on > 0.5]
    assert len(hot) and (hot[:, 0] == WIDTH).all() and (np.abs(hot[:, 1] - 360) < 90).all()


# ---------------------------------------------------------------------------- what of the rules can be seen
def test_everything_is_drawn_where_it_is_and_nothing_is_changed(cast):
    rocks = [_rock(k % 3, 200.0 + 150 * k, 150.0 + 60 * k, seed=k) for k in range(6)]
    game = _state(rocks=rocks, saucers=[_saucer(True, 300.0, 500.0), _saucer(False, 900.0, 200.0)], alive=True, sx=1000.0, sy=600.0, bullets=[[500.0, 100.0, 800.0, 0.0, 1.0]],
                  ebullets=[[520.0, 420.0, 0.0, 300.0, 1.0]])
    before = repr([(k.x, k.y, k.ang) for k in rocks]) + repr(random.getstate())
    r = Recorder()
    cast.draw(r, game, (0, 0, WIDTH, HEIGHT), 1.0)
    assert repr([(k.x, k.y, k.ang) for k in rocks]) + repr(random.getstate()) == before
    hearts = [p for p, _k in r.named("heart")]
    assert len(hearts) == 6 and all(min(math.dist(p, (k.x, k.y)) for p in hearts) < 0.01 for k in rocks)
    assert r.named("paint")[0][0] == pytest.approx((1000.0, 600.0), abs=0.01)
    assert r.named("brass")[0][0] == pytest.approx((300.0, 500.0), abs=0.01) and r.named("chrome")[0][0] == pytest.approx((900.0, 200.0), abs=0.01)
    shots = [p for p, _k in r.named("bulb")]
    assert any(p == pytest.approx((500.0, 100.0), abs=0.01) for p in shots) and any(p == pytest.approx((520.0, 420.0), abs=0.01) for p in shots)


def test_a_rock_keeps_its_shape_and_tumbles_as_the_rules_turn_it(cast):
    rock = _rock(0)
    which, first = cast.lie(rock)
    rock.x, rock.y = 10.0, 20.0
    assert cast.lie(rock)[0] == which and np.array_equal(cast.lie(rock)[1], first)
    rock.ang += 0.5
    _w, turned = cast.lie(rock)
    size = 46 / fd.METRE
    turn = turned @ np.linalg.inv(first)
    assert math.acos((np.trace(turn) - 1) / 2) == pytest.approx(0.5, abs=1e-3)
    assert np.linalg.det(turned) == pytest.approx(size ** 3, rel=1e-4)
    shapes_ = {rk.character(_rock(0, seed=i))[0] for i in range(60)}
    assert shapes_ == set(range(rk.SHAPES[0]))                                                # all of them turn up


def test_the_ship_points_where_it_flies_and_blinks_while_it_is_safe(cast):
    for angle in (0.0, 1.1, -2.4):
        m = cs.turned(2.0, 3.0, angle)
        nose = m @ np.array((1.0, 0, 0, 0))
        assert nose[[0, 2]] == pytest.approx((math.cos(angle), math.sin(angle)))
    seen = set()
    for left in np.linspace(1.9, 0.5, 40):
        r = Recorder()
        cast.draw(r, _state(alive=True, invuln=float(left)), (0, 0, WIDTH, HEIGHT), 0.0)
        seen.add(round(r.named("paint")[0][1], 2))
    assert len(seen) == 2
    r = Recorder()
    cast.draw(r, _state(), (0, 0, WIDTH, HEIGHT), 0.0)
    assert not r.calls                                                                        # nothing there, nothing drawn


class Fires:
    """Stands in for what paints fire: counts what there is of each kind."""

    def __init__(self):
        self.made = []

    def __getattr__(self, name):
        return lambda *what, **_kw: self.made.append((name, what))

    def count(self, name):
        return sum(n == name for n, _w in self.made)


def test_a_flame_only_when_it_thrusts(cast):
    def flames(thrusting: bool):
        fires, state = Fires(), _state(alive=True, thrusting=thrusting, braking=False)
        for _ in range(30):
            cast.flight.update(state, 1 / 60)
        cast.draw(Recorder(), state, (0, 0, WIDTH, HEIGHT), 0.0, fires)
        return fires.count("flame")

    assert flames(True) == 1 and flames(False) == 0


def test_shots_have_a_light_of_their_own_and_ships_a_ground_to_stand_out_from(cast):
    fires = Fires()
    cast.draw(Recorder(), _state(alive=True, saucers=[_saucer(True, 300.0, 500.0)], bullets=[[500.0, 100.0, 800.0, 0.0, 1.0]], ebullets=[[520.0, 420.0, 0.0, 300.0, 1.0]]), (0, 0, WIDTH, HEIGHT), 0.0, fires)
    assert fires.count("bolt") == 2
    mine, theirs = (w for n, w in fires.made if n == "bolt")
    assert np.linalg.norm(mine[1]) > 2 * np.linalg.norm(theirs[1])                            # yours are drawn out long, theirs stay round
    shades = [w[0] for n, w in fires.made if n == "halo" and len(w) > 3 and w[3] > 0.2]
    assert len(shades) == 2 and np.allclose(sorted(fd.back(x, z) for x, _y, z in shades), [(300.0, 500.0), (640.0, 360.0)])


def test_your_shots_and_theirs_cannot_be_mixed_up():
    """Yours are long and cold, theirs round and red."""
    assert cs.DART[2] > cs.DART[0] + 60 and cs.BALL[0] > cs.BALL[2] + 60


def test_the_further_past_the_edge_the_darker(cast):
    """In a wide window a good part of the sky shows twice, and nobody is to steer round what is not there."""
    r = Recorder()
    cast.draw(r, _state(rocks=[_rock(0, 640.0, 360.0), _rock(1, 1270.0, 360.0)], alive=True, sx=300.0, sy=300.0), a.window(a.camera(32 / 9), 32 / 9), 0.0)
    for name in ("crust", "paint"):
        for (x, y), k in r.named(name):
            assert k == pytest.approx(float(fd.light(x, y)), abs=1e-5)
    assert {round(k, 2) for (x, _y), k in r.named("crust") if x < -300} == {fd.FAR}


def test_the_cast_forgets_rocks_that_are_gone():
    cast = cs.Cast(None, a.LOOKS["thaw"])
    for wave in range(12):
        rocks = [_rock(2, seed=wave * 30 + i) for i in range(20)]
        cast.draw(Recorder(), _state(rocks=rocks), (0, 0, WIDTH, HEIGHT), 0.0)
        assert len(cast.known) <= 4 * 20 + 40
    cast.draw(Recorder(), _state(), (0, 0, WIDTH, HEIGHT), 0.0)
    assert not cast.known


# ---------------------------------------------------------------------------- drawn
SIZE = (960, 540)
LUMA = np.array([0.2126, 0.7152, 0.0722])


@pytest.fixture(scope="module")
def stage():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    try:
        win = Window(SIZE, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    ctx = win.ctx
    r = Renderer3D(ctx, SIZE, shadow_size=1024, cascades=1)
    r.ssao_radius, r.ssao_strength = 0.35, 1.0
    frame, edge, belt, heavens, kept = Frame(ctx, SIZE), sk.Edge(ctx), sk.Belt(ctx), sk.Heavens(ctx), {}

    def shot(key, state, day=None, bloom=None):
        look = a.LOOKS[key]
        if (key, day) not in kept:
            kept[key, day] = a.environment(ctx, look, day, samples=16), cs.Cast(ctx, look)
        env, cast = kept[key, day]
        heavens.make(key, SIZE[1])
        heavens.blaze.clear(1.0)
        belt.wear(cast.rocks)
        cam = a.camera(SIZE[0] / SIZE[1])
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = far - 12.0, far + 12.0
        r.begin(cam, env, time=1.0)
        glare = heavens.show(r, key, cam, SIZE[0] / SIZE[1], 1.0)
        frame.post.update(**{**a.POST, **look.post, "glare": glare, **({} if bloom is None else {"bloom": bloom})})
        belt.draw(r, SIZE[0] / SIZE[1], 1.0, heavens.sky(key).place.gas.slope)
        edge.draw(r, look, lane=0.0)
        cast.draw(r, state, a.window(cam, SIZE[0] / SIZE[1]), 1.0, heavens.blaze)
        r.draw_extra(heavens.blaze)
        r.lights = cast.lights[:64]
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        assert ctx.error == "GL_NO_ERROR"
        return np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(float)

    return shot


def _patch(img, x, y, half):
    u, v = a.on_screen(a.camera(SIZE[0] / SIZE[1]), SIZE[0] / SIZE[1], x, y)
    i, j = round(u * SIZE[0]), round(v * SIZE[1])
    return img[max(j - half, 0):j + half + 1, max(i - half, 0):i + half + 1]


SPOTS = [(130.0 + 204 * i, 120.0 + 160 * j) for j in range(4) for i in range(6)]
DAYS = [(k, None) for k in a.PLACES] + [("home", 0.0), ("home", 0.5), ("home", 1.0)]


@pytest.mark.parametrize(("key", "day"), DAYS)
@pytest.mark.parametrize("what", ["large", "medium", "small", "ship", "big", "little"])
def test_everything_stands_out_wherever_it_is(stage, what, key, day):
    """Over the bright side of a world, over its night side and among the stars, whatever can hurt you looks unlike what is behind it."""
    bare = stage(key, _state(), day)
    size = {"large": 0, "medium": 1, "small": 2}
    if what in size:
        half = round(classic.ROCK_RADIUS[size[what]] * 0.55)
        full = stage(key, _state(rocks=[_rock(size[what], x, y, seed=i) for i, (x, y) in enumerate(SPOTS)]), day)
        spots = SPOTS
    elif what == "ship":
        half, spots = 9, SPOTS[::3]
        full = np.zeros_like(bare)
        for x, y in spots:                                                                    # (there is only one ship)
            one = stage(key, _state(alive=True, sx=x, sy=y, sang=x), day)
            u, v = a.on_screen(a.camera(SIZE[0] / SIZE[1]), SIZE[0] / SIZE[1], x, y)
            i, j = round(u * SIZE[0]), round(v * SIZE[1])
            full[j - 20:j + 21, i - 20:i + 21] = one[j - 20:j + 21, i - 20:i + 21]
    else:
        half, spots = (14, SPOTS) if what == "big" else (9, SPOTS)
        full = stage(key, _state(saucers=[_saucer(what == "big", x, y) for x, y in SPOTS]), day)
    weak = []
    for x, y in spots:
        before, after = _patch(bare, x, y, half), _patch(full, x, y, half)
        differs = np.linalg.norm(after - before.mean(axis=(0, 1)), axis=2)
        weak.append((float(np.sort(differs.ravel())[-differs.size // 4:].mean()), (x, y)))
    assert min(weak)[0] > 60, (key, day, what, min(weak))


@pytest.mark.parametrize("key", list(a.LOOKS))
def test_a_world_never_outshines_the_rocks(stage, key):
    day = 1.0 if key == "home" else None
    bare = stage(key, _state(), day) @ LUMA
    full = stage(key, _state(rocks=[_rock(i % 3, x, y, seed=i) for i, (x, y) in enumerate(SPOTS)]), day) @ LUMA
    bright = [np.percentile(_patch(full, x, y, round(classic.ROCK_RADIUS[i % 3] * 0.6)), 90) for i, (x, y) in enumerate(SPOTS)]
    assert np.percentile(bare, 95) < 0.8 * np.median(bright)


def test_a_rock_has_a_side_in_the_sun_and_a_side_in_the_dark(stage):
    """One hard sun: that is what makes it round."""
    for key in a.PLACES:
        sun = a.sun_of(a.LOOKS[key])[0][[0, 2]]
        sun = sun / np.linalg.norm(sun)
        img = stage(key, _state(rocks=[_rock(0, x, y, seed=i) for i, (x, y) in enumerate(SPOTS)]), bloom=0.0) @ LUMA
        lit, dark = [], []
        for x, y in SPOTS:
            for k, out in ((1, lit), (-1, dark)):
                out.append(_patch(img, x + 26 * k * sun[0], y + 26 * k * sun[1], 6).mean())
        assert np.mean(lit) > 1.6 * np.mean(dark), (key, np.mean(lit), np.mean(dark))


def test_what_waits_past_the_edge_is_the_same_rock_in_the_same_sun(stage):
    """(The two are seen from different sides, so nothing but the light on what is in the sun has to look the same.)"""
    img = stage("thaw", _state(rocks=[_rock(0, 1279.0, 360.0)]), bloom=0.0) @ LUMA
    itself, again = (np.percentile(_patch(img, x, 360.0, 24), 98) for x in (1279.0, -1.0))
    assert itself > 110 and again == pytest.approx(itself, rel=0.15)
