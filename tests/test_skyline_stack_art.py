"""Skyline Stack's art for the engine remake: the rules both windows play by, floors that are exactly as big as the game says,
the city, clouds and Earth round the tower, and the camera. The rules decide what is true; the picture has to agree."""

import math
import random

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.engine import mesh, painting
from arcadium.games.skyline_stack import art3d as a
from arcadium.games.skyline_stack import city3d, floor_color, rules
from arcadium.games.skyline_stack import surfaces3d as sf
from arcadium.games.skyline_stack import tower3d as t3
from arcadium.games.skyline_stack import world3d as w3

WALLS = {"+x": (1, 0, 0), "-x": (-1, 0, 0), "+z": (0, 0, 1), "-z": (0, 0, -1)}
ASPECTS = (16 / 9, 16 / 10, 4 / 3, 21 / 9)


class Recorder:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.reflection_plane = None
        self.calls = []

    def draw(self, data, mat, m=None, tint=(1, 1, 1, 1)):
        self.calls.append((mat.name, data, [m3.identity() if m is None else m], tint))

    def draw_instanced(self, data, mat, mats, tints=None):
        assert tints is None or len(tints) == len(mats)
        self.calls.append((mat.name, data, list(mats), tints))

    def names(self):
        return {c[0] for c in self.calls}


@pytest.fixture(scope="module")
def kit():
    return a.Kit(None)


@pytest.fixture(scope="module")
def world(kit):
    """Everything round the tower. The big pictures take seconds each and are not looked at here: small ones stand in."""
    w = w3.World(kit)
    globe, flat = sf.earth(256), np.zeros((8, 8, 4), np.uint8)
    small = {"cloud": lambda *_a, **_k: (np.zeros((8, 8)), np.ones((8, 8))), "earth": lambda: globe, "street": lambda: (flat,) * 3, "plaza": lambda: (flat,) * 3}
    real = {name: getattr(sf, name) for name in small}
    try:
        for name, make in small.items():
            setattr(sf, name, make)
        for name in w3.PARTS:
            w.part(name)
    finally:
        for name, make in real.items():
            setattr(sf, name, make)
    return w


@pytest.fixture(scope="module")
def plan(world):
    return world.part("city").plan


def _sound(data):
    p, n, idx = data.positions, data.normals, data.indices
    assert len(idx) and len(idx) % 3 == 0 and idx.max() < len(p)
    assert np.isfinite(p).all() and np.isfinite(data.uvs).all()
    assert np.abs(np.linalg.norm(n, axis=1) - 1).max() < 1e-3


def _facing(data):
    """How far each triangle's winding agrees with its normals: negative where one would be drawn inside out."""
    tri = data.indices.reshape(-1, 3)
    p = data.positions[tri].astype(float)
    return (np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) * data.normals[tri[:, 0]]).sum(axis=1)


def _screen(cam, aspect, pts):
    return m3.transform_points(cam.projection(aspect) @ cam.view(), pts)


# ---------------------------------------------------------------------------- the rules
def test_a_drop_keeps_what_overlaps_and_lets_the_rest_fall():
    rng = random.Random(3)
    kinds = set()
    for _ in range(4000):
        centre, size = [rng.uniform(-2, 2), rng.uniform(-2, 2)], [rng.uniform(0.3, 4), rng.uniform(0.3, 4)]
        axis, chain = rng.randrange(2), rng.randrange(5)
        at = centre[axis] + rng.uniform(-1.2, 1.2) * size[axis]
        was = list(centre), list(size)
        d = rules.drop(centre, size, axis, at, chain)
        assert (centre, size) == was                                # the floor below is left alone
        kinds.add(d.kind)
        other, lo, hi = 1 - axis, centre[axis] - size[axis] / 2, centre[axis] + size[axis] / 2
        slab = at - size[axis] / 2, at + size[axis] / 2
        if d.kind == "cut":
            a0, a1 = d.centre[axis] - d.size[axis] / 2, d.centre[axis] + d.size[axis] / 2
            assert (a0, a1) == pytest.approx((max(lo, slab[0]), min(hi, slab[1])))       # exactly what lies on the tower
            b0, b1 = d.piece_at - d.piece / 2, d.piece_at + d.piece / 2
            assert (b0, b1) == pytest.approx((hi, slab[1]) if d.side > 0 else (slab[0], lo))
            assert d.size[axis] >= rules.MIN_OVERLAP - 1e-9 and d.share == pytest.approx(d.piece / size[axis])
            assert (d.centre[other], d.size[other]) == (centre[other], size[other]) and not d.grew
        elif d.kind == "miss":
            assert min(hi, slab[1]) - max(lo, slab[0]) <= rules.MIN_OVERLAP + 1e-9
            assert (d.piece_at, d.piece) == (at, size[axis]) and (d.centre, d.size) == (centre, size)
        else:
            assert abs(at - centre[axis]) <= rules.PERFECT and d.piece_at is None and d.centre == centre
            assert d.grew == (chain + 1 >= rules.GROW_FROM)
            assert d.size == pytest.approx([min(rules.START_SIZE, s + rules.GROW) for s in size] if d.grew else size)
    assert kinds == {"perfect", "cut", "miss"}


def test_floors_never_grow_past_the_first_one_and_zen_is_kinder():
    full = [rules.START_SIZE] * 2
    d = rules.drop([0, 0], full, 0, 0.1, 8)
    assert d.kind == "perfect" and d.size == full and not d.grew
    at = (rules.PERFECT + rules.ZEN_PERFECT) / 2
    assert rules.drop([0, 0], full, 0, at, 0).kind == "cut" and rules.drop([0, 0], full, 0, at, 0, zen=True).kind == "perfect"
    thin = rules.drop([0, 0], [1.4, 4], 0, 0.9, 0, zen=True)
    assert thin.kind == "cut" and thin.size[0] == rules.ZEN_MIN
    for zen in (False, True):
        pace = [rules.omega(n, zen) for n in range(80)]
        assert pace == sorted(pace) and pace[0] < pace[20]
    assert max(rules.omega(n, True) for n in range(80)) < 2.0 < rules.omega(40)
    assert [rules.axis_of(n) for n in range(4)] == [0, 1, 0, 1]
    assert rules.swing(1.0, math.pi / 2) == 1.0 + rules.AMP


def test_the_classic_window_plays_by_the_same_rules():
    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id

    app = App(headless=True, storage=Storage(memory=True))
    app.storage.game("skyline_stack")["seen_help"] = True
    app.launch(by_id("skyline_stack"), "Classic")
    random.seed(8)
    g = app.current_game
    pick = random.Random(5)
    for _ in range(14):
        s, top = g.slab, g.top
        s["pos"] = top.c[s["axis"]] + pick.choice((0.0, 0.05, pick.uniform(-0.4, 0.4)))
        s["spawn"] = 1.0
        want = rules.drop(top.c, top.s, s["axis"], s["pos"], g.combo)
        pieces = len(g.pieces)
        g._drop()
        assert (list(g.top.c), list(g.top.s)) == (want.centre, want.size) and g.top is not top
        assert (len(g.pieces) > pieces) == (want.piece_at is not None)
        assert g.slab["axis"] == rules.axis_of(len(g.floors) - 1)


# ---------------------------------------------------------------------------- floors
def _plans():
    rng = np.random.default_rng(4)
    yield t3.Plan(4.0, 4.0)
    yield t3.Plan(0.14, 4.0, 1.0, 0.0, ("-x",), 3)
    yield t3.Plan(0.14, 0.14, 1.0, -1.0, ("-x", "+z"), 4)
    for k in range(24):
        w, d = rng.uniform(0.15, 4, 2)
        yield t3.Plan(float(w), float(d), *rng.uniform(-1, 1, 2).tolist(), tuple(s for s in WALLS if rng.random() < 0.3), k)


@pytest.mark.parametrize("plan_", list(_plans()))
def test_a_floor_is_exactly_as_big_as_the_games_slab(plan_):
    """Nothing stands out past the edge: what the player sees overlap is what overlaps."""
    parts = t3.storey(plan_)
    everything = np.concatenate([p.positions for p in parts.values()])
    half = np.array((plan_.w / 2, rules.SLAB_H, plan_.d / 2))
    assert np.allclose(everything.max(axis=0), half, atol=1e-5) and np.allclose(everything.min(axis=0), half * (-1, 0, -1), atol=1e-5)
    for data in parts.values():
        _sound(data)
        assert _facing(data).min() > -1e-9
    assert ("open" in parts) == bool(plan_.cuts) and set(parts) <= set(t3.PARTS)
    glass = {tuple(n) for n in np.round(parts["glass"].normals).tolist()} if "glass" in parts else set()
    bare = {tuple(n) for n in np.round(parts["open"].normals).tolist()} if plan_.cuts else set()
    assert bare == {WALLS[s] for s in plan_.cuts} and glass == set(WALLS.values()) - bare                 # a cut has no windows


def _across(data, normal, x_axis, height):
    """For one wall: where along it (in the world) which part of the picture is, as a line (slope, start)."""
    on = np.all(np.round(data.normals) == normal, axis=1) & (np.abs(data.positions[:, 1] - height) < 0.3)
    p, u = data.positions[on][:, x_axis], data.uvs[on][:, 0]
    return np.polyfit(p.astype(float), u.astype(float), 1)


@pytest.mark.parametrize("axis", [0, 1])
@pytest.mark.parametrize("side", [-1, 1])
def test_a_cut_goes_through_the_windows_where_they_are(kit, axis, side):
    """The same room is at the same place in the whole floor, in what is left of it, and in the piece that falls."""
    size, at = (3.2, 2.6), 0.45 * side
    whole = a.Block(kit, (at, 0) if axis == 0 else (0, at), size, 6)
    d = rules.drop((0, 0), size, axis, at, 0)
    off = lambda c: tuple(c[k] - whole.centre[k] for k in (0, 1))  # noqa: E731
    centre = list(d.centre)
    centre[axis] = d.piece_at
    left = list(d.size)
    left[axis] = d.piece
    stays = a.Block(kit, d.centre, d.size, 6, off(d.centre), ((axis, d.side),))
    falls = a.Block(kit, centre, left, 6, off(centre), ((axis, -d.side),))
    lines = []
    for b in (whole, stays, falls):
        x = t3.place(b.centre)[0 if axis == 0 else 2]
        wall = (0, 0, 1) if axis == 0 else (1, 0, 0)                 # the wall the player sees that runs along the cut's axis
        slope, start = _across(b.meshes["glass"], wall, 0 if axis == 0 else 2, 0.3)
        lines.append((slope, start - slope * x))
    assert np.allclose(lines, lines[0], atol=1e-4)
    # the open side of what stays looks towards the piece, and the other way round
    for b, way in ((stays, d.side), (falls, -d.side)):
        n = b.meshes["open"].normals[0]
        assert np.allclose(n, t3.place((way, 0) if axis == 0 else (0, way)), atol=1e-6)


def test_a_floor_stands_where_the_game_has_it(kit):
    b = a.Block(kit, (0.7, -0.4), (2.0, 1.0), 9)
    lo, hi = np.array([np.inf] * 3), np.array([-np.inf] * 3)
    for data in b.meshes.values():
        p = m3.transform_points(b.matrix(), data.positions)
        lo, hi = np.minimum(lo, p.min(axis=0)), np.maximum(hi, p.max(axis=0))
    assert np.allclose((lo[1], hi[1]), (9 * rules.SLAB_H, 10 * rules.SLAB_H), atol=1e-4)
    assert np.allclose((lo[0], hi[0]), (-0.3, 1.7), atol=1e-4) and np.allclose((-hi[2], -lo[2]), (-0.9, 0.1), atol=1e-4)
    squashed = m3.transform_points(b.matrix(squash=0.2), [(0, rules.SLAB_H, 0), (0, 0, 0)])
    assert squashed[0][1] - squashed[1][1] == pytest.approx(rules.SLAB_H * 0.8) and squashed[1][1] == pytest.approx(9 * rules.SLAB_H)


def test_every_floor_wears_the_games_colour(kit):
    for n in (0, 7, 15, 22, 40):
        tint = np.array(a.Block(kit, (0, 0), (1, 1), n).tints["band"][:3])
        want = np.array(a.lin(floor_color(n)))
        assert tint.argmax() == want.argmax() and tint.argmin() == want.argmin()


def test_the_shade_shows_exactly_what_will_stay(kit):
    rng = random.Random(2)
    for _ in range(60):
        size, axis = (rng.uniform(1, 4), rng.uniform(1, 4)), rng.randrange(2)
        at = [0.3, -0.2]
        at[axis] += rng.uniform(0.2, 0.8) * rng.choice((-1, 1)) * size[axis]
        d = rules.drop((0.3, -0.2), size, axis, at[axis], 0)
        rec = Recorder()
        kit.draw_shade(rec, ((0.3, -0.2), size), at, size, 5.0)
        if d.kind == "miss":
            continue
        (_name, data, (m,), _t), = rec.calls
        p = m3.transform_points(m, data.positions)
        x, y, z = t3.place(d.centre, 5.0)
        assert np.allclose(p.max(axis=0), (x + d.size[0] / 2, y + 0.004, z + d.size[1] / 2), atol=1e-4)
        assert np.allclose(p.min(axis=0), (x - d.size[0] / 2, y + 0.004, z - d.size[1] / 2), atol=1e-4)
    rec = Recorder()
    kit.draw_shade(rec, ((0, 0), (1, 1)), (3, 0), (1, 1), 5.0)
    assert not rec.calls                                             # nothing under it, nothing to show


# ---------------------------------------------------------------------------- what sits on the floors
def test_gardens_grow_only_where_a_floor_is_left_open():
    rng = random.Random(6)
    planted = 0
    for k in range(80):
        size = (rng.uniform(0.5, 4), rng.uniform(0.5, 4))
        axis = k % 2
        d = rules.drop((0.2, 0.4), size, axis, (0.2, 0.4)[axis] + rng.uniform(-0.7, 0.7) * size[axis], 0)
        if d.kind != "cut":
            continue
        below, above = ((0.2, 0.4), size), (d.centre, d.size)
        strips = t3.ledges(below, above)
        assert sum((x1 - x0) * (z1 - z0) for x0, z0, x1, z1 in strips) <= size[0] * size[1] - d.size[0] * d.size[1] + 1e-6
        for x, _y, z, s, _turn, kind in t3.garden(strips, 1.0, k):
            planted += 1
            q = (x, -z)                                              # back in the game's own (x, z)
            assert kind in (0, 1, 2)
            assert all(abs(q[i] - below[0][i]) + s * 0.5 <= size[i] / 2 + 0.02 for i in (0, 1))                 # not over the edge ...
            assert max(abs(q[i] - above[0][i]) - above[1][i] / 2 for i in (0, 1)) >= s * 0.5 - 0.02             # ... nor in the wall
    assert planted > 200
    assert not t3.ledges(((0, 0), (2, 2)), ((0, 0), (2.2, 2.2)))     # a floor that grew back leaves no ledge


def test_lifters_hold_a_floor_by_its_roof():
    parts = t3.lifter()
    foot = min(p.positions[:, 1].min() for p in parts.values())
    assert foot == pytest.approx(-t3.LIFT_UP, abs=0.005)
    for w, d in ((4, 4), (1.2, 4), (0.2, 0.2)):
        at = t3.lifters(w, d)
        assert len(at) == 4 and all(abs(x) < w / 2 and abs(z) < d / 2 and y == rules.SLAB_H + t3.LIFT_UP for x, y, z, _t in at)
    for data in (*parts.values(), t3.fan(), t3.shrub(1)):
        _sound(data)


def test_a_perfect_landing_sends_a_ring_of_light_outwards(kit):
    reach = []
    for k in (0.0, 0.3, 0.9):
        rec = Recorder()
        kit.draw_ripple(rec, (0.5, 0.5), (2, 3), 4.0, k)
        (_n, data, mats, tints), = rec.calls
        p = np.concatenate([m3.transform_points(m, data.positions) for m in mats])
        reach.append((np.ptp(p[:, 0]), float(tints[0][0])))
        assert (p[:, 0].max() + p[:, 0].min()) / 2 == pytest.approx(0.5) and (p[:, 2].max() + p[:, 2].min()) / 2 == pytest.approx(-0.5)
    assert reach[0][0] > 2 and reach[0][0] < reach[1][0] < reach[2][0] and reach[0][1] > reach[1][1] > reach[2][1]


# ---------------------------------------------------------------------------- the camera
def test_the_camera_is_the_classic_games_own():
    """The same view, so the same timing looks the same."""
    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id

    app = App(headless=True, storage=Storage(memory=True))
    app.storage.game("skyline_stack")["seen_help"] = True
    app.launch(by_id("skyline_stack"), "Classic")
    g = app.current_game
    app.settings["reduced_motion"] = True
    g.top.c[0], g.top.c[1] = 0.8, -0.6
    for _ in range(400):
        g._update_camera(1 / 60)
    old, new = g.cam, a.camera(len(g.floors) * rules.SLAB_H, (0.8, -0.6), old_sway(g))
    x, y, z = old.pos
    assert np.allclose(new.position, (x, y, -z), atol=0.12)
    ahead = np.subtract(new.target, new.position)
    ahead /= np.linalg.norm(ahead)
    want = (math.sin(old.yaw) * math.cos(old.pitch), math.sin(old.pitch), -math.cos(old.yaw) * math.cos(old.pitch))
    assert np.allclose(ahead, want, atol=1e-3) and new.fov == 30


def old_sway(g):
    return g.cam.yaw + math.pi / 4


@pytest.mark.parametrize("aspect", ASPECTS)
def test_the_floor_in_the_air_never_leaves_the_picture(aspect):
    for n in (1, 9, 30, 80):
        top = n * rules.SLAB_H
        for middle in ((0, 0), (1.2, -1.2), (-1.5, 1.0)):
            cam = a.camera(top, middle)
            for axis in (0, 1):
                for way in (-1, 1):
                    at = list(middle)
                    at[axis] += way * rules.AMP
                    pts = [t3.place((at[0] + sx * 0.5, at[1] + sz * 0.5), top + rules.HOVER) for sx in (-1, 1) for sz in (-1, 1)]
                    p = _screen(cam, aspect, pts)
                    assert np.abs(p[:, :2]).max() < 0.97, (n, middle, axis, way)


def test_the_whole_tower_fits_when_a_run_is_over():
    for n in (1, 5, 20, 60, 120):
        cam = a.tower_view(n)
        p = _screen(cam, 16 / 9, [(x, y, z) for x in (-2, 2) for z in (-2, 2) for y in (0, n * rules.SLAB_H)])
        assert np.abs(p[:, :2]).max() < 0.95 and (n < 20 or np.ptp(p[:, 1]) > 0.6)


# ---------------------------------------------------------------------------- the five heights
def test_the_climb_goes_through_five_heights_in_order():
    starts = [k.floor for k in a.LOOKS.values()]
    assert starts[0] == 0 and starts == sorted(set(starts)) and len(starts) == 5
    assert [a.place_at(n).key for n in (0, starts[1] - 1, starts[1], starts[-1], 500)] == ["street", "street", "rooftops", "space", "space"]
    for look in a.LOOKS.values():
        assert 30 < look.sun[0] < 60 and 90 < look.sun[1] < 130     # light from the left, so the two walls in sight differ
    city = [w3.sink(n) for n in range(60)]
    assert city[:10] == [0] * 10 and all(x <= y for x, y in zip(city, city[1:], strict=False))                  # the foot stays put while it can be seen
    dips = [w3.horizon(n) for n in range(46, 100)]
    assert dips == sorted(dips)


def test_the_edge_of_the_earth_shows_over_the_tower():
    for n in (46, 60, 120):
        cam = a.camera(n * rules.SLAB_H)
        eye, dip = np.asarray(cam.position), w3.horizon(n)
        rim = eye + 500 * np.array((-math.sqrt(0.5) * math.cos(dip), -math.sin(dip), -math.sqrt(0.5) * math.cos(dip)))
        high = _screen(cam, 16 / 9, [rim])[0][1]
        roof = _screen(cam, 16 / 9, [(x, n * rules.SLAB_H + 1.2, z) for x in (-2, 2) for z in (-2, 2)])[:, 1].max()
        assert roof + 0.1 < high < 0.95


def test_the_climb_is_one_way_up_without_a_jump():
    """From one height to the next everything changes bit by bit: the light, the haze, what is there, and how far down the city is."""
    seen, last = set(), None
    for n in np.arange(0, 70, 0.1):
        now = w3.air(n)
        shares = np.array([now.share(k) for k in a.PLACES])
        assert shares.sum() == pytest.approx(1.0) and shares.min() >= 0
        values = np.array([*shares, *now.fog[0], now.fog[1] * 50, now.fog[2], *now.post.values(), now.mix("rooms")])
        if last is not None:
            assert np.abs(values - last).max() < 0.07, n
        last = values
        seen.add((now.a.key, now.b.key))
    assert len(seen) == 5
    for look in a.LOOKS.values():                                    # each is all there soon after it has been reached
        assert w3.air(look.floor + rules.AFTER).share(look.key) == 1.0
    assert w3.air(w3.HOME).share("rooftops") == 1.0 and w3.sink(w3.HOME) == 0.0                                  # and a finished tower stands in the city


@pytest.mark.parametrize("key", ["clouds", "high"])
def test_no_cloud_drifts_in_front_of_what_the_player_is_doing(world, key):
    """At every floor at which they can be seen, wherever they have drifted to."""
    edge = np.linspace(-2, 2, 9)
    drawn = 0
    for n in range(10, 48):
        climb = n + 0.4
        if w3.air(climb).share(key) < 0.02:
            continue
        top = n * rules.SLAB_H
        cam = a.camera(top)
        # the top three floors, and the slab in the air from one end of its swing to the other
        spots = [t3.place((x, z), top - k * rules.SLAB_H) for k in range(4) for x in edge for z in edge]
        spots += [t3.place((x + o * (1 - k), z + o * k), top + h) for k in (0, 1) for o in np.linspace(-rules.AMP, rules.AMP, 9) for x in edge for z in edge for h in (rules.HOVER, rules.HOVER + rules.SLAB_H)]
        view, proj = np.asarray(cam.view(), float), np.asarray(cam.projection(16 / 9), float)

        def eyes(pts, view=view, proj=proj):
            """Where points are in the picture, and how far off."""
            q = np.c_[np.asarray(pts, float), np.ones(len(pts))] @ view.T
            far = -q[:, 2]
            return q[:, 0] * proj[0, 0] / far, q[:, 1] * proj[1, 1] / far, far

        x, y, far = eyes(spots)
        for t in (0.0, 31.4, 94.2):                                  # (they sway to and fro)
            rec = Recorder()
            world.part("clouds").draw(rec, w3.air(climb), climb, cam, t)
            for (_n, data, (m,), tint) in rec.calls:
                if tint[3] != pytest.approx(w3.air(climb).share(key)) or tint[3] == 0.5:
                    continue
                cards = m3.transform_points(m, data.positions)
                cx, cy, cf = (v.reshape(-1, 4) for v in eyes(cards))
                for k in np.nonzero(cf.min(axis=1) > 1.0)[0]:
                    drawn += 1
                    over = (x > cx[k].min()) & (x < cx[k].max()) & (y > cy[k].min()) & (y < cy[k].max())
                    assert not (over & (far > cf[k].min())).any(), (n, t, k)
    assert drawn > 1000


# ---------------------------------------------------------------------------- the city
def _hidden(plan, eye, ends, down=0.0):
    """Which of these points a building stands in front of."""
    boxes = np.array([(x - w / 2, 0, z - d / 2, x + w / 2, h * 1.12, z + d / 2) for x, z, w, d, h, *_ in plan.buildings])
    lo, hi = boxes[:, :3] - (0, down, 0), boxes[:, 3:] - (0, down, 0)
    out = []
    for end in ends:
        way = np.subtract(end, eye)
        way = np.where(np.abs(way) < 1e-9, 1e-9, way)
        t0, t1 = (lo - eye) / way, (hi - eye) / way
        into, leaves = np.minimum(t0, t1).max(axis=1), np.maximum(t0, t1).min(axis=1)
        if ((into < leaves) & (leaves > 0) & (into < 1)).any():
            out.append(end)
    return out


def test_no_building_ever_stands_before_the_tower(plan):
    """Lines from the eye to all the player has to see, at every height at which the city is near ..."""
    x, z, _w, _d, h, *_ = plan.buildings[0]
    assert _hidden(plan, np.array((x, h / 2, z - 40)), [(x, h / 2, z + 40)])                       # (a line through a house is noticed)
    for n in range(0, 26):
        top = n * rules.SLAB_H
        ends = [t3.place(q, y) for y in (max(0.0, top - 6), top, top + 1.2) for q in ((-2, -2), (2, 2), (-2, 2), (2, -2), (5.4, 0), (-5.4, 0), (0, 5.4), (0, -5.4))]
        assert not _hidden(plan, np.asarray(a.camera(top).position), ends, w3.sink(n)), n
    for n in (4, 12, 25, 60):                                        # ... and from all round it when a run is over
        ends = [(x, y, z) for y in np.linspace(0.3, n * rules.SLAB_H, 6) for x, z in ((-2, 0), (2, 0), (0, -2), (0, 2))]
        for turn in range(12):
            assert not _hidden(plan, np.asarray(a.tower_view(n, a.YAW + turn * math.tau / 12).position), ends), (n, turn)


def test_buildings_keep_to_their_blocks_and_parks_stay_open(plan):
    for x, z, w, d, h, style, _ring in plan.buildings:
        i, j = round(x / sf.PITCH), round(z / sf.PITCH)
        assert (i, j) != (0, 0) and (i, j) not in city3d.PARKS and style in sf.STYLES
        assert abs(x - i * sf.PITCH) + w / 2 <= city3d.WALK + 1e-6 and abs(z - j * sf.PITCH) + d / 2 <= city3d.WALK + 1e-6
        assert h / city3d.FLOOR == pytest.approx(round(h / city3d.FLOOR))                                       # whole storeys only
    assert len(plan.buildings) > 600
    for x, _y, z, _s, _a in plan.trees:                               # no tree in the road
        off = [min(abs(v - k * sf.PITCH) for k in range(-9, 9)) for v in (x, z)]
        assert max(off) < sf.BLOCK


def test_cars_drive_on_their_side_and_the_way_they_face():
    t = city3d.Traffic()
    drove = np.zeros(len(t.at), bool)
    for now in np.arange(0.0, 2 * city3d.CYCLE, 1.5):
        a0, a1 = t.matrices(now), t.matrices(now + 0.05)
        step = (a1 - a0)[:, :3, 3]
        far = np.linalg.norm(step, axis=1)
        moved = (far > 1e-6) & (far < 1)                             # all but those that come round again at the end of the street
        drove |= moved
        assert ((step * a0[:, :3, 0]).sum(axis=1)[moved] > 0).all() and far[moved].max() < 0.2
        off = np.min([np.abs(a0[:, k, 3, None] - (np.arange(-9, 9) + 0.5) * sf.PITCH).min(axis=1) for k in (0, 2)], axis=0)
        assert off.max() < 1.6                                       # in a lane, never on the pavement
        assert np.abs(a0[:, [0, 2], 3]).max(axis=1).min() > city3d.SITE              # nor across the square
    assert drove.all(), "nobody waits for ever"


def test_cars_wait_at_the_lights_and_never_run_into_one_another():
    t = city3d.Traffic()
    k, lane, _way, a, *_ = t.at.T
    lanes = np.unique(np.stack([k, lane, a], axis=1), axis=0, return_inverse=True)[1].reshape(-1)
    ends = (t.first + 1.5) * sf.PITCH, (t.first + t.count - 1.5) * sf.PITCH                      # (there they come round again, out of sight)
    waited = np.zeros(len(t.at), bool)
    last = None
    for now in np.arange(0.0, 2 * city3d.CYCLE, 0.1):
        s, along = t.places(now)
        order = np.lexsort((s, lanes))
        q = s[order]
        same = (np.diff(lanes[order]) == 0) & (q[1:] < ends[1]) & (q[:-1] > ends[0])
        assert np.diff(q)[same].min() > 0.85                         # a car is 0.8 long
        c = (k + 0.5) * sf.PITCH + lane
        x, z = np.where(along, s, c), np.where(along, c, s)
        gap = np.maximum(np.abs(x[along][:, None] - x[~along]), np.abs(z[along][:, None] - z[~along]))
        assert gap.min() > 0.6, now                                  # nor do those who drive across
        if last is not None:
            waited |= np.abs(s - last) < 1e-9
            still = np.abs(s - last) < 1e-9
            from_crossing = np.abs((s[still] / sf.PITCH) % 1.0 - 0.5) * sf.PITCH
            assert from_crossing.min() > 2.4                         # they wait before the stripes, not on them
        last = s
    assert waited.all()


def test_the_city_is_sound(plan, world):
    for data in [*plan.walls.values(), plan.parts, *city3d.car(), *city3d.walker(), city3d.lamp_post(), city3d.tree_trunk(), w3._ground(), w3._cap(), w3._beam_card()]:
        _sound(data)
    for data in plan.walls.values():
        assert _facing(data).min() > 0
    assert _facing(world.part("city").ground).min() > 0 and _facing(world.part("earth").globe).min() > 0


def test_each_height_draws_what_belongs_to_it(world):
    seen = {}
    for key, look in a.LOOKS.items():
        rec, climb = Recorder(), look.floor + 2.0
        world.draw(rec, climb, a.camera(climb * rules.SLAB_H), 1.0)
        seen[key] = rec.names()
        assert (rec.reflection_plane is not None) == (key in ("street", "rooftops"))
        assert all(np.isfinite(m).all() for c in rec.calls for m in c[2])
        assert len(w3.lights(w3.air(climb))) == (12 if key == "street" else 0)
    assert {"road", "plaza", "umbrella", "lacquer"} <= seen["street"] and "cloud" not in seen["street"]
    assert {"road", "cloud"} <= seen["clouds"] and seen["high"] == {"cloud"}
    assert seen["space"] == {"earth", "air", "spark"}
    rec = Recorder()
    world.draw(rec, w3.HOME, a.tower_view(80), 1.0, whole=True)
    assert "road" in rec.names() and "cloud" not in rec.names() and rec.reflection_plane == 0.0


def test_the_earth_lies_behind_every_cloud(world):
    """While one gives way to the other both are there: seen from the same place, no cloud may cut into the ground."""
    climb = 45.0
    cam = a.camera(climb * rules.SLAB_H)
    rec = Recorder()
    world.draw(rec, climb, cam, 0.0)
    eye = np.asarray(cam.position, float)
    clouds = [m3.transform_points(m, d.positions) for n, d, ms, _t in rec.calls if n == "cloud" for m in ms]
    dip = w3.horizon(climb)
    middle, wide = eye - (0, w3.RADIUS * w3.AWAY / math.cos(dip), 0), w3.RADIUS * w3.AWAY
    ahead = np.asarray(cam.target) - eye
    ahead /= np.linalg.norm(ahead)
    for pts in clouds:
        shown = (pts - eye) @ ahead > 1.0
        assert (np.linalg.norm(pts - middle, axis=1)[shown] > wide).all()
    towns, = (m3.transform_points(ms[0], d.positions) for _n, d, ms, _t in rec.calls if d is world.part("earth").towns)
    towns = towns[np.linalg.norm(towns - eye, axis=1) < 0.9 * wide * math.tan(dip)]                              # (this side of its edge)
    assert len(towns) > 1000 and (np.linalg.norm(towns - middle, axis=1) > wide).all()                           # they shine on it, not from inside it


def test_the_city_sinks_with_the_step_back_at_the_end():
    """Seen from far off the clouds lie further apart, so the city has to be deeper to stay under them."""
    near, far = a.camera(30 * rules.SLAB_H), a.tower_view(80)
    assert w3.wide(near) == pytest.approx(1.0, abs=0.02) and w3.wide(far) > 3
    assert w3.depth(25, near) == pytest.approx(w3.sink(25), rel=0.02) and w3.depth(25, far) == pytest.approx(w3.sink(25) * w3.wide(far))
    assert w3.depth(w3.HOME, far) == 0.0                             # and at its foot again when the view has arrived
    assert w3.fog(w3.air(25), far, 25).max_opacity == 1.0 and w3.fog(w3.air(w3.HOME), far, w3.HOME).max_opacity < 0.95


def test_the_world_is_made_only_when_it_is_needed(kit):
    made = []

    class Part:
        def __init__(self, name):
            made.append(name)
            self.things = []

        def draw(self, *_a, **_k):
            pass

        def release(self):
            made.append("gone")

    class World(w3.World):
        MAKERS = {name: lambda _kit, name=name: Part(name) for name in w3.PARTS}

    w = World(lambda: kit)
    for climb in (1.0, 5.0, 40.0, 60.0):
        w.draw(Recorder(), climb, a.camera(climb * rules.SLAB_H), 0.0)
    assert made == ["city", "clouds", "earth"]
    w.release()
    assert made[3:] == ["gone"] * 3


def test_what_is_not_there_yet_is_left_out():
    """The game never waits for a painting while it is played."""
    from arcadium.engine.ahead import Ahead

    ahead = Ahead(threaded=True)
    try:
        w = w3.World(None, ahead)                                    # (nothing could be made from this)
        rec = Recorder()
        for climb in (1.0, 20.0, 40.0, 60.0):
            w.draw(rec, climb, a.camera(climb * rules.SLAB_H), 0.0)
        assert not rec.calls
    finally:
        ahead.release()


def test_the_haze_is_as_bright_as_the_look_says():
    """The renderer lights fog by the sky; the look's own colour has to come out all the same."""
    from arcadium.engine.material import srgb_to_linear

    cam = a.camera(3.0)
    for look in a.LOOKS.values():
        fog = w3.fog(w3.air(look.floor + rules.AFTER), cam)
        assert np.allclose([srgb_to_linear(c) * look.air for c in fog.color], [srgb_to_linear(c) for c in look.fog[0]], atol=1e-3)
        assert fog.start > a.DISTANCE + 2                            # it never lies on the tower


# ---------------------------------------------------------------------------- a tall tower
def test_floors_that_have_stood_for_a_while_are_joined_into_one_piece(kit):
    """Eight floors in as many draws as one, looking exactly as they did."""
    blocks = [a.Block(kit, (0.1 * n, 0), (4 - 0.2 * n, 4), n) for n in range(a.JOINED)]
    for one, above in zip(blocks, blocks[1:], strict=False):
        one.grow((above.centre, above.size))
    section = a.Section(kit, blocks)
    assert (section.first, section.count) == (0, a.JOINED)
    alone, joined = Recorder(), Recorder()
    for b in blocks:
        b.draw(alone, b.matrix())
    section.draw(joined)
    assert len(joined.calls) <= 3 < len(alone.calls)
    tris = lambda rec: sum(len(d.indices) * len(ms) for _n, d, ms, _t in rec.calls)  # noqa: E731
    box = lambda rec: np.concatenate([m3.transform_points(m, d.positions) for _n, d, ms, _t in rec.calls for m in ms])  # noqa: E731
    assert tris(alone) == tris(joined)
    for end in (np.min, np.max):
        assert np.allclose(end(box(alone), axis=0), end(box(joined), axis=0), atol=1e-5)
    assert sum(len(b) for b in section.bushes if b is not None) == sum(len(k) for b in blocks if b.bushes for k in b.bushes if k is not None)
    under = Recorder()
    section.draw_under(under, 12.0)
    pts = box(under)
    assert pts[:, 1].max() == pytest.approx(0.0, abs=0.05) and pts[:, 1].min() < -12.0                           # it goes on below, without a gap


# ---------------------------------------------------------------------------- the pictures
def test_the_pictures_are_painted_and_fit_together():
    base, light = sf.rooms()
    assert base.shape == light.shape and base.dtype == np.uint8 and base[..., :3].std() > 12
    rows, cols = sf.ROOMS[1], sf.ROOMS[0]
    h, w = base.shape[0] // rows, base.shape[1] // cols
    glow = light[..., :3].reshape(rows, h, cols, w, 3).mean(axis=(1, 3, 4))
    assert (glow > 40).mean() > 0.4 and (glow < 25).any()            # most rooms are lit, and somebody is always out
    for style in sf.STYLES:
        colour, lit, rough = sf.facade(style)
        assert colour.shape[:2] == lit.shape[:2] == rough.shape[:2] and lit[..., :3].max() > 150
        for img in (colour, lit):                                    # they repeat: the seams show no more than the rest
            f = img[..., :3].astype(int)
            assert np.abs(f[:, 0] - f[:, -1]).mean() < 60 and np.abs(f[0] - f[-1]).mean() < 60
    for pictures in (sf.street(256), sf.plaza(256)):
        assert {p.shape for p in pictures} == {(256, 256, 4)} and all(p[..., :3].std() > 2 for p in pictures)
    earth, crowd = sf.earth(256)
    assert earth.shape == (256, 256, 4) and 0.05 < (crowd > 0.05).mean() < 0.6
    lit, solid = painting.cloud(2, size=(64, 48, 24))
    assert lit.shape == solid.shape and lit.min() >= 0 and lit.max() <= 1.001 and solid[0].max() < 0.2 < solid.max()


def test_painting_helpers():
    p = painting
    assert p.step(0, 1, np.array([-1, 0.5, 2])).tolist() == [0, 0.5, 1]
    assert p.rgba(np.ones((2, 3)), 0.5)[0, 0].tolist() == [255, 255, 255, 128]
    assert np.allclose(p.mix(np.zeros((1, 1, 3)), np.ones((1, 1, 3)), np.full((1, 1), 0.25)), 0.25)
    n = p.rough(40, 30, 4, 3, 7)
    assert n.shape == (30, 40) and n.min() == 0 and n.max() == 1 and np.array_equal(n, p.rough(40, 30, 4, 3, 7))


def test_it_always_looks_the_same_and_leaves_the_games_chance_alone(kit):
    def make():
        b = a.Block(kit, (0, 0), (3, 2), 5, (0.2, 0), ((0, 1),))
        b.grow(((0.3, 0), (2.2, 2)))
        return b, city3d.buildings()

    random.seed(4)
    np.random.seed(4)
    want = random.random(), np.random.random()
    random.seed(4)
    np.random.seed(4)
    (one, first), (two, second) = make(), make()
    assert (random.random(), np.random.random()) == want
    assert first == second
    for k in one.meshes:
        assert np.array_equal(one.meshes[k].positions, two.meshes[k].positions) and np.array_equal(one.meshes[k].uvs, two.meshes[k].uvs)
    assert all(p is None and q is None or np.array_equal(p, q) for p, q in zip(one.bushes, two.bushes, strict=True)) and any(p is not None for p in one.bushes)


# ---------------------------------------------------------------------------- on the screen
def test_a_tower_draws_with_lit_rooms_and_the_shade_of_the_next_floor():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    size = (480, 270)
    try:
        win = Window(size, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    kit = a.Kit(win.ctx)
    look = a.LOOKS["street"]
    kit.set_light(look.rooms)
    env = a.environment(win.ctx, look, size=(128, 64), samples=16)
    r = Renderer3D(win.ctx, size, shadow_size=1024, cascades=2)
    r.ssao = False
    frame = Frame(win.ctx, size)
    frame.post.update(vignette=0.0, bloom=0.0)
    blocks = [a.Block(kit, (0, 0), (4, 4), n) for n in (0, 1)]
    table = mesh.Mesh(win.ctx, mesh.plane(60, 60))
    cam = a.camera(2 * rules.SLAB_H)
    r.shadow_near, r.shadow_distance = 8.0, 40.0

    def shot(shade=None, floors=blocks):
        r.begin(cam, env, lights=[], fog=None, time=0.0)
        r.draw(table, kit.trim, m3.translate(0, -0.01, 0))
        for b in floors:
            b.draw(r)
        if shade is not None:
            kit.draw_shade(r, ((0, 0), (4, 4)), shade, (4, 4), 2 * rules.SLAB_H)
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        return np.frombuffer(win.read(), np.uint8).reshape(size[1], size[0], 3).astype(int)

    def pixel(p):
        q = _screen(cam, 16 / 9, [p])[0]
        return round((0.5 - q[1] / 2) * size[1]), round((q[0] / 2 + 0.5) * size[0])

    bare, tower = shot(floors=[]), shot()
    y, x = pixel((0.3, 2 * rules.SLAB_H, 0.3))
    roof = tower[y - 6:y + 7, x - 6:x + 7].mean(axis=(0, 1))
    assert roof[2] > roof[0] + 15 and roof.sum() > 200              # the roof wears the floor's blue
    wall = np.array([tower[pixel((2.0, y0, z))] for z in np.linspace(-1.7, 1.7, 24) for y0 in (0.25, 0.32, 0.87, 0.94)])
    assert (wall[:, 0] > wall[:, 2] + 25).mean() > 0.2               # and warm rooms are lit behind its glass
    changed = np.abs(tower - bare).max(axis=2) > 12
    ys, xs = np.nonzero(changed)
    corners = np.array([pixel(q) for q in ((-2, 1.24, 2), (2, 1.24, -2), (2, 0, 2), (-2, 1.24, -2))])
    assert xs.min() >= corners[:, 1].min() - 40 and xs.max() <= corners[:, 1].max() + 40                       # nothing sticks out (but its shadow)
    half = shot(shade=(2.4, 0))                                      # the next floor is over the right part of the roof
    dark, light = pixel((1.2, 1.24, 0.0)), pixel((-1.4, 1.24, 0.0))
    assert half[dark].sum() < tower[dark].sum() * 0.85 and abs(half[light].sum() - tower[light].sum()) < 12
    for b in blocks:
        b.release()
    kit.release()
