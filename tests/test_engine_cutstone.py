"""Stones that light goes through (engine/cutstone.py), and the six cuts of Gem Cascade."""

import numpy as np
import pytest

from arcadium.engine import cutstone, mesh
from arcadium.games.gem_cascade import art3d
from arcadium.games.gem_cascade import board as B

CUBE = [(1, 0, 0, 1), (-1, 0, 0, 1), (0, 1, 0, 1), (0, -1, 0, 1), (0, 0, 1, 1), (0, 0, -1, 1)]


def _volume(data: mesh.MeshData) -> float:
    a, b, c = (data.positions[data.indices.reshape(-1, 3)[:, k]].astype(float) for k in range(3))
    return float((a * np.cross(b, c)).sum() / 6)


def test_a_cut_is_the_body_behind_all_its_faces():
    planes, data = cutstone.cut([*CUBE, (0, 0, 1, 5)])                   # the last face is too far out to touch it
    assert len(planes) == 6
    assert _volume(data) == pytest.approx(8.0)
    corner = np.array((1, 1, 1)) / 3**0.5
    planes, data = cutstone.cut([*CUBE, (*corner, 2 / 3**0.5)])
    assert len(planes) == 7
    assert _volume(data) == pytest.approx(8.0 - 1 / 6)               # one corner taken off


def test_too_many_faces_are_refused():
    a = np.linspace(0, 2 * np.pi, cutstone.MOST + 1, endpoint=False)
    with pytest.raises(ValueError):
        cutstone.cut([*((np.cos(t), np.sin(t), 0, 1) for t in a), (0, 0, 1, 1), (0, 0, -1, 1)])


@pytest.mark.parametrize("kind", range(7))
def test_every_stone_is_whole_and_fits_its_seat(kind):
    planes, data = art3d.stone(kind)
    p = data.positions
    assert (p @ planes[:, :3].T <= planes[:, 3] + 1e-4).all()
    assert _volume(data) > 0.6                                       # every face looks outwards
    edges: dict = {}
    key = [tuple(np.round(v, 4)) for v in p]
    for tri in data.indices.reshape(-1, 3):
        for a, b in ((0, 1), (1, 2), (2, 0)):
            e = key[tri[a]], key[tri[b]]
            if e[0] != e[1]:
                edges[e] = edges.get(e, 0) + 1
    # (a corner of one face can lie on the edge of another, so only the area is asked to close)
    tri = p[data.indices.reshape(-1, 3)].astype(float)
    assert np.abs(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]).sum(0)).max() < 1e-3
    half = art3d.CELL / 2
    assert np.abs(p[:, :2]).max() * art3d.GEM < half
    assert p[:, 2].max() * art3d.GEM < 0.06


def test_the_six_kinds_have_six_silhouettes():
    y, x = np.mgrid[-1.2:1.2:80j, -1.2:1.2:80j]
    shapes = []
    for kind in range(B.KINDS):
        o = art3d._outline(kind)
        e = np.roll(o, -1, 0) - o
        turn = (e[:, 0, None, None] * (y - o[:, 1, None, None]) - e[:, 1, None, None] * (x - o[:, 0, None, None]))
        shapes.append((turn > 0).all(0))
    for a in range(B.KINDS):
        assert shapes[a].sum() > 1000
        for b in range(a):
            assert (shapes[a] ^ shapes[b]).sum() / (shapes[a] | shapes[b]).sum() > 0.13, (a, b)


def test_cells_lie_where_the_rules_put_them():
    left, top = art3d.cell(0, 0)
    right, low = art3d.cell(B.N - 1, B.N - 1)
    assert (left, right) == pytest.approx((-right, -left))
    assert top > low > 0
    assert art3d.wall(0, top)[2] < art3d.wall(0, low)[2]             # it leans back
    assert art3d.wall(0, 0)[1] == pytest.approx(art3d.FOOT)


@pytest.mark.parametrize("aspect", [32 / 9, 16 / 9, 4 / 3, 1.0, 9 / 16])
def test_the_whole_wall_is_in_every_window(aspect):
    cam = art3d.camera(aspect)
    see = cam.projection(aspect) @ cam.view()
    for x in (-art3d.GAUGE, art3d.GAUGE):
        for y in (0.0, 2 * art3d.HALF):
            q = see @ np.append(art3d.wall(x, y), 1.0)
            assert np.abs(q[:2] / q[3]).max() < 0.99


def test_light_gathers_below_a_stone():
    pic = art3d.light_below(0, 48, 20000)
    assert pic.shape == (48, 48)
    assert pic.max() == 1.0
    assert pic[0].max() < 0.2


def test_stones_are_seen_in_their_colours():
    from .conftest import needs_graphics

    needs_graphics()
    from arcadium.engine import Frame, Window
    from arcadium.engine import math3d as m3
    from arcadium.engine.environment import Environment
    from arcadium.engine.renderer3d import Camera, Renderer3D

    win = Window((240, 80), headless=True)
    env = Environment.sky(win.ctx)
    frame, r = Frame(win.ctx, (240, 80)), Renderer3D(win.ctx, (240, 80))
    stones = cutstone.Gems(win.ctx, [art3d.stone(k) for k in range(3)])
    r.sky = False
    r.begin(Camera(position=(0, 0, 8), target=(0, 0, 0), fov=17.0), env)
    stones.begin()
    for k, colour in enumerate(((0.9, 0.02, 0.02), (0.02, 0.9, 0.02), (0.02, 0.02, 0.9))):
        stones.put(k, m3.translate((k - 1) * 2.4, 0, 0), (*colour, 0.0))
    r.draw_solid(stones)
    frame.begin()
    r.render(frame)
    frame.end(win.screen)
    img = np.frombuffer(win.read(), np.uint8).reshape(80, 240, 3).astype(float)
    for k in range(3):
        mean = img[25:55, k * 80 + 25:k * 80 + 55].mean((0, 1))
        assert mean.argmax() == k
        assert mean[k] > 1.5 * np.delete(mean, k).max()
        assert img[25:55, k * 80 + 25:k * 80 + 55, k].std() > 8        # facets, not a flat patch
    for thing in (stones, r, frame, env):
        thing.release()
