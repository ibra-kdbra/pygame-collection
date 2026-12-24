"""Lantern Maze's art for the engine remake: the pieces its five places are built from, the halls they stand up as, and
the lantern, the crystals and the portal."""

import math
import random

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.games.lantern_maze import art3d as a
from arcadium.games.lantern_maze import cast3d as c3
from arcadium.games.lantern_maze import game as classic
from arcadium.games.lantern_maze import props3d as p3
from arcadium.games.lantern_maze import stone3d as st
from arcadium.games.lantern_maze.maze import Level, is_dim_floor

FLOORS = {"crypt": 9, "cellars": 2, "roots": 3, "cisterns": 8, "deep": 16}         # one with loops and halls, a small one, ...


@pytest.fixture(scope="module")
def kit():
    return a.Kit()                                                 # without a window: the pieces are plain data


@pytest.fixture(scope="module")
def halls(kit):
    return {key: a.Halls(kit, Level(floor, random.Random(5)), a.PLACES[key]) for key, floor in FLOORS.items()}


def _corners(data) -> np.ndarray:
    return data.positions[data.indices.reshape(-1, 3)].astype(float)


def _facing(data) -> float:
    """Share of the surface whose triangles face the way its normals do."""
    t = _corners(data)
    face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    size = np.linalg.norm(face, axis=1)
    ok = (face * data.normals[data.indices.reshape(-1, 3)].sum(axis=1)).sum(axis=1) >= 0
    return float(size[ok].sum() / size.sum())


# ---------------------------------------------------------------------------- pieces
@pytest.mark.parametrize("name", list(a.PIECES))
def test_every_piece_is_sound(kit, name):
    d = kit.piece(name)
    assert len(d.indices) and np.isfinite(d.positions).all() and np.isfinite(d.uvs).all()
    assert np.allclose(np.linalg.norm(d.normals, axis=1), 1.0, atol=1e-3)
    assert np.isfinite(d.tangents).all()
    assert _facing(d) > 0.99
    # the picture on it is never mirrored part way across a stone, which would turn its bumps inside out
    w = np.sign(d.tangents[:, 3])[d.indices.reshape(-1, 3)]
    t = _corners(d)
    size = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1)
    assert size[np.abs(w.sum(axis=1)) < 3].sum() < 0.01 * size.sum()


@pytest.mark.parametrize("name", list(a.PROPS))
def test_nothing_against_a_wall_is_in_the_way(kit, name):
    """The explorer keeps RADIUS from every wall; what stands there reaches out less far than that."""
    keeps = classic.RADIUS * st.CELL
    assert keeps > p3.REACH
    for pick in range(a.PROPS[name][0]):
        parts = kit.prop(name, pick)
        assert parts
        for surface, d in parts:
            assert _facing(d) > (0.97 if surface != "leaf" else 0.0), (name, surface)
            if name == "danglers":                                 # these hang from the vault, above everyone's head
                assert d.positions[:, 1].min() > 2.0
                continue
            low = d.positions[d.positions[:, 1] < 1.9]            # a cobweb over one's head is in nobody's way
            if len(low):
                assert low[:, 2].max() <= p3.REACH + 1e-3, (name, surface)
            assert np.abs(d.positions[:, 0]).max() < st.HALF, (name, surface)
            assert d.positions[:, 1].min() > -0.2


def test_the_way_through_is_clear(kit):
    """Arches, beams and vaults stay above the lantern and the eye, wherever the explorer can stand."""
    keeps = classic.RADIUS * st.CELL
    for name in ("arch", "lintel", "vault", "web", "joists", "hanging"):
        for pick in range(a.PIECES[name][0]):
            p = kit.piece(name, pick).positions
            middle = np.abs(p[:, 0]) < (st.HALF - keeps if name != "joists" else 9.0)          # beams have no corners half way
            if name in ("vault", "web", "hanging"):
                middle &= np.abs(p[:, 2]) < st.HALF - keeps
            assert p[middle, 1].min() > a.EYE + 0.45, name
    # and the floors are something to walk on
    for name in ("flags", "stepping", "setts", "causeway"):
        p = kit.piece(name).positions
        assert -0.02 < np.quantile(p[:, 1], 0.95) < 0.09, name


@pytest.mark.parametrize("name", ["arch", "column", "pier", "post", "cluster"])
def test_a_stand_in_casts_the_shadow_of_what_it_stands_for(kit, name):
    real, block = kit.piece(name).positions, kit.piece(a.SHADOW[name]).positions
    assert (np.abs(block.max(axis=0) - real.max(axis=0)) < 0.25).all()
    assert (np.abs(block[:, :3:2]).max(axis=0) < np.abs(real[:, :3:2]).max(axis=0) + 0.06).all()    # no wider: it would shade its own face
    assert len(kit.piece(a.SHADOW[name]).indices) < len(kit.piece(name).indices)


def test_every_place_has_what_it_asks_for(kit):
    assert set(FLOORS) == set(a.PLACES)
    for p in a.PLACES.values():
        assert set(p.walls) == {1, 2, 3} and len(set(p.walls.values())) == 3           # the three kinds of wall stay landmarks
        used = [q for layers in p.walls.values() for q in layers] + [p.ceiling, p.floor, p.upright, *p.span, *p.ledge]
        for name, surface in used:
            assert name in a.PIECES and kit.surface(surface, p, casts=False).casts_shadow is False
        for name, _s, share in p.over:
            assert (name in a.PIECES or name in a.PROPS) and 0 < share <= 1
        for name, share in p.props:
            assert 0 < share < 1
            for surface, _d in kit.prop(name):
                kit.surface(surface, p)
        assert sum(s for _n, s in p.props) < 0.7


def test_floors_take_the_places_in_turn():
    keys = [a.place_for(f, is_dim_floor(f)).key for f in range(1, 21)]
    assert keys[:4] == ["crypt", "cellars", "roots", "cisterns"] and keys[4:12] == keys[:4] * 2
    assert keys[15] == keys[19] == "deep" and keys[12:15] == keys[:3]


# ---------------------------------------------------------------------------- halls
def _placed(h, names, kit, solid=True):
    """Where a kind of piece stands, as (x, z) in the maze's units, with the cells that own each."""
    ids = {id(kit.piece(n, i)) for n in names for i in range(a.PIECES[n][0])}
    at, own = [], []
    for part, _mat, _block, mats, owners, _t in h.batches:
        if id(part) in ids:
            at += [(m[0, 3] / st.CELL, m[2, 3] / st.CELL) for m in mats]
            own += list(owners)
    return at, own


@pytest.mark.parametrize("key", list(FLOORS))
def test_a_floor_is_built_whole(kit, halls, key):
    """Every open cell has a floor and a ceiling, and every side of it that is wall has a wall, also for the shadows."""
    h, p = halls[key], a.PLACES[key]
    lv = h.level
    cells = {(x, y) for y in range(lv.gh) for x in range(lv.gw) if lv.open(x, y)}
    floors = ("sunk", "stepping") if p.floor[0] == "sunk" else (p.floor[0],)
    for names in (floors, (p.ceiling[0],)):
        at, _own = _placed(h, names, kit)
        assert sorted((int(x), int(z)) for x, z in at) == sorted(cells)
    sides = {(x, y, dx, dy) for x, y in cells for dx, dy in a.SIDES if not lv.open(x + dx, y + dy)}
    for names in ({layers[0][0] for layers in p.walls.values()} | {"niche"}, ("block_wall", "block_niche")):
        at, own = _placed(h, names, kit)
        got = set()
        for (x, z), o in zip(at, own, strict=True):
            cx, cy = int(o[0]) % lv.gw, int(o[0]) // lv.gw
            got.add((cx, cy, round((x - cx - 0.5) * 2), round((z - cy - 0.5) * 2)))
        assert got == sides and len(at) == len(sides)
    assert h.wall_props > 0
    if p.water:
        assert len(_placed(h, ("water",), kit)[0]) == len(cells)


def test_a_floor_always_looks_the_same_and_leaves_the_games_chance_alone(kit):
    rng = random.Random(8)
    lv = Level(5, rng)
    before, cells = rng.getstate(), list(lv.grid)
    state = random.getstate()
    one, two = (a.Halls(kit, lv, a.PLACES["crypt"]) for _ in range(2))
    assert rng.getstate() == before and random.getstate() == state and lv.grid == cells
    assert len(one.batches) == len(two.batches)
    for p, q in zip(one.batches, two.batches, strict=True):
        assert p[0] is q[0] and np.array_equal(p[3], q[3])


def test_nothing_the_explorer_can_see_is_left_out(halls):
    """From many spots, each line of sight only crosses cells that ``see`` keeps, and ``in_view`` keeps those in the picture."""
    rng = np.random.default_rng(3)
    for h in halls.values():
        lv = h.level
        cells = [(x, y) for y in range(lv.gh) for x in range(lv.gw) if lv.open(x, y)]
        for _ in range(40):
            cx, cy = cells[rng.integers(len(cells))]
            x, y = cx + rng.uniform(0.22, 0.78), cy + rng.uniform(0.22, 0.78)
            seen, look = h.see(x, y), rng.uniform(-math.pi, math.pi)
            view = h.in_view(x, y, look, 0.8)
            for off in np.linspace(-0.79, 0.79, 24):
                px, py = x, y
                while lv.open(int(px), int(py)):
                    i = int(py) * lv.gw + int(px)
                    assert seen[i] and view[i]
                    px, py = px + math.cos(look + off) * 0.07, py + math.sin(look + off) * 0.07


def test_only_what_shows_is_drawn(halls):
    class Counter:
        n = 0

        def draw_instanced(self, _part, _mat, mats, _tints):
            self.n += len(mats)

    h = halls["crypt"]
    for b in h.batches:                                            # plain data has no index_count
        b[0].index_count = len(b[0].indices)
    x, y = h.level.start_pos()
    some, every = Counter(), sum(len(b[3]) for b in h.batches)
    tris = h.draw(some, x, y, h.level.start_angle())
    assert 0 < some.n < every * 0.5 and 5_000 < tris < 600_000


# ---------------------------------------------------------------------------- the lantern, the crystals, the portal
def _bounds(pose, only=None):
    lo, hi = np.full(3, 99.0), np.full(3, -99.0)
    for part, _mat, m, _tint in pose:
        if only is None or any(part is q for q in only):
            p = part.positions @ m[:3, :3].T + m[:3, 3]
            lo, hi = np.minimum(lo, p.min(axis=0)), np.maximum(hi, p.max(axis=0))
    return lo, hi


def test_the_lantern_shows_how_much_oil_is_left():
    lan = c3.Lantern()
    levels, flames = [], []
    for fuel in (1.0, 0.75, 0.5, 0.25, 0.05):
        pose = lan.pose(fuel, 1.0, hand=False)
        lo, hi = _bounds(pose)
        assert lo[1] == pytest.approx(-c3.HANGS, abs=0.03) and hi[1] < 0.03
        by = {}
        for part, mat, m, _t in pose:
            by.setdefault(mat.name, []).append((part, m))
        oil, flame = (by[n][0] for n in ("oil", "flame"))
        for (part, m), out in ((oil, levels), (flame, flames)):
            p = part.positions @ m[:3, :3].T + m[:3, 3]
            out.append(p[:, 1].max() - p[:, 1].min())
    assert levels == sorted(levels, reverse=True) and levels[0] > 4 * levels[-1]
    assert flames == sorted(flames, reverse=True) and flames[0] > 1.5 * flames[-1]
    # nothing of it shades the light it gives
    assert not any(mat.casts_shadow for _p, mat, _m, _t in lan.pose(1.0))


def test_the_lantern_is_never_held_through_a_wall(halls):
    """Wherever the explorer can stand and whichever way they look, the lantern hangs in the open, and in the picture."""
    rng = np.random.default_rng(11)
    lan = c3.Lantern()
    lo, hi = _bounds(lan.pose(1.0, hand=False))
    wide = max(hi[0], -lo[0], hi[2], -lo[2]) * a.SMALL
    worst, free = 9.0, 0
    for h in halls.values():
        lv = h.level
        cells = [(x, y) for y in range(lv.gh) for x in range(lv.gw) if lv.open(x, y)]
        done = 0
        while done < 250:
            cx, cy = cells[rng.integers(len(cells))]
            x, y = cx + rng.random(), cy + rng.random()
            r = classic.RADIUS
            if not all(lv.open(int(x + i), int(y + j)) for i in (-r, r) for j in (-r, r)):
                continue
            done += 1
            ang = rng.uniform(-math.pi, math.pi)
            back = a.drawn_in(lv, x, y, ang)
            _m, (fx, fy, fz) = a.carry(x, y, ang, back=back)
            fx, fz = fx / st.CELL, fz / st.CELL
            assert lv.open(int(fx), int(fz))
            for j in range(int(fz) - 1, int(fz) + 2):
                for i in range(int(fx) - 1, int(fx) + 2):
                    if not lv.open(i, j):
                        worst = min(worst, st.CELL * math.hypot(max(i - fx, 0, fx - i - 1), max(j - fz, 0, fz - j - 1)))
            free += back == 0
            cam = a.camera(x, y, ang)
            q = m3.transform_points(cam.projection(16 / 9) @ cam.view(), [(fx * st.CELL, fy, fz * st.CELL)])[0]
            assert 0 < q[0] < 0.98 and -0.98 < q[1] < 0
    assert worst > wide + 0.03                                     # its brass included
    assert free > 250                                              # and mostly it needs no drawing in at all


def test_the_light_reaches_as_far_as_it_does_in_the_game():
    for place in a.PLACES.values():
        near, far = a.lamp(place, (0, 1, 0), 9.0), a.lamp(place, (0, 1, 0), 23.0)
        assert near[0].range == 9.0 and far[0].range == 23.0 and far[0].intensity > near[0].intensity
        assert sum(lt.shadows for lt in far) == 1
    # a crystal's light ends before the far side of any wall it is next to
    for kind in (0, 1):
        assert a.crystal_light(0, 0, kind).range < st.HALF + st.CELL


def test_the_two_crystals_differ_in_shape_as_well_as_colour():
    gems = c3.Crystals()
    (lo0, hi0), (lo1, hi1) = (_bounds(gems.pose(k, 0.7, 0.3)) for k in (0, 1))
    core = [len({id(p) for p, *_ in gems.pose(k)}) for k in (0, 1)]
    assert (hi1 - lo1)[1] > (hi0 - lo0)[1] and core[0] >= 2 and core[1] >= 2
    for t in np.linspace(0, 9, 12):                                # they turn and bob, and stay off the floor and the arches
        for k in (0, 1):
            lo, hi = _bounds(gems.pose(k, t, 0.3))
            assert 1.05 + lo[1] > 0.3 and 1.05 + hi[1] < st.SPRING and max(hi[0], hi[2], -lo[0], -lo[2]) < 0.6


def test_the_portal_turns_inside_its_cell():
    gate = c3.Portal()
    for t in np.linspace(0, 20, 21):
        lo, hi = _bounds(gate.pose(t))
        assert max(hi[0], hi[2], -lo[0], -lo[2]) < st.HALF - 0.2 and hi[1] < 2.75 and lo[1] > -0.06
    one, two = gate.turns(0.0), gate.turns(1.3)
    assert len(one) >= 3 and not any(np.allclose(p, q) for p, q in zip(one, two, strict=True))


def test_a_floor_draws_and_the_lantern_lights_it():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    size = (320, 180)
    try:
        win = Window(size, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    kit = a.Kit(win.ctx)
    lan, gate = c3.Lantern(win.ctx), c3.Portal(win.ctx, kit.picture("slate"))
    env = a.dark(win.ctx)
    r = Renderer3D(win.ctx, size, shadow_size=16, cascades=0)
    r.lamp_shadow_size = 256
    frame = Frame(win.ctx, size)
    place = a.PLACES["cisterns"]
    lv = Level(8, random.Random(7))                                # its portal stands at the end of a long hall
    h = a.Halls(kit, lv, place)
    ex, ey = lv.exit
    assert all(lv.open(ex + k, ey) and not lv.open(ex + k, ey - 1) and not lv.open(ex + k, ey + 1) for k in range(5))
    x, y, ang = ex + 4.0, ey + 0.64, math.radians(188)

    def shot(fuel, power):
        a.set_place(env, r, frame, place)
        held, flame = a.carry(x, y, ang)
        ex, ey = lv.exit_pos()
        lights = (a.lamp(place, flame, fuel) if fuel else []) + ([a.portal_light(ex, ey, power)] if power else [])
        r.begin(a.camera(x, y, ang), env, lights=lights, fog=None, time=0.0)
        h.draw(r, x, y, ang)
        for pose, at in ((lan.pose(0.5), held), (gate.pose(0.0), m3.translate(ex * st.CELL, 0, ey * st.CELL))):
            for part, mat, m, tint in pose:
                r.draw(part, mat, at @ m, tint=tint or (1, 1, 1, 1))
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        return np.frombuffer(win.read(), np.uint8).reshape(size[1], size[0], 3).astype(int)

    out, low, full = shot(0, 0), shot(9.0, 0), shot(23.0, 0)
    wall = (slice(50, 130), slice(5, 60))                          # the bricks on the left, beside the explorer
    assert out[wall].mean() < 25 < low[wall].mean() < full[wall].mean()
    assert full[wall].reshape(-1, 3).mean(axis=0)[0] > full[wall].reshape(-1, 3).mean(axis=0)[2] + 15       # by a warm light
    lit = shot(23.0, 1.0)
    glow = (lit - full)[60:110, 118:170].reshape(-1, 3).mean(axis=0)           # the hall round the portal
    assert glow[2] > 15 and glow[2] > glow[0] + 8
    assert np.abs((lit - full)[wall]).mean() < 6                               # which doesn't reach this far
    for thing in (kit, lan, gate, r, frame, env):
        if hasattr(thing, "release"):
            thing.release()
