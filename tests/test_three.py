"""Checks for the low-poly 3D renderer."""

import math

import pygame

from arcadium.gfx import three as T


def _renderer():
    r = T.Renderer(size=(640, 360), fog=((0, 0, 0), 10, 50))
    cam = T.Camera((0, 0, -5))
    r.begin(cam)
    return r


def test_projection_centre_and_sides():
    r = _renderer()
    x, y, z = r.project((0, 0, 0))
    assert abs(x - 320) < 1e-6 and abs(y - 180) < 1e-6 and abs(z - 5) < 1e-6
    right = r.project((1, 0, 0))
    up = r.project((0, 1, 0))
    assert right[0] > 320 and up[1] < 180
    assert r.project((0, 0, -10)) is None


def test_cube_shows_at_most_three_faces():
    r = _renderer()
    cube = T.box(1, 1, 1)
    r.add(cube, rot=(0.6, 0.4, 0))
    assert 1 <= len(r._layers[1]) <= 3
    r.begin(r.camera)
    r.add(cube)  # straight on: only the front face
    assert len(r._layers[1]) == 1


def test_primitive_normals_point_outwards():
    for mesh in (T.box(), T.pyramid(), T.prism(), T.sphere(detail=1), T.cone()):
        for face, n in zip(mesh.faces, mesh.normals, strict=True):
            c = [sum(mesh.verts[i][k] for i in face) / len(face) for k in range(3)]
            assert T.dot(n, T.sub(c, mesh.center)) > 0


def test_concave_extrusion_orientation():
    star = [(math.cos(i * math.pi / 5) * (1 if i % 2 == 0 else 0.4),
             math.sin(i * math.pi / 5) * (1 if i % 2 == 0 else 0.4)) for i in range(10)]
    for outline in (star, list(reversed(star))):
        m = T.extrude(outline, 0.5)
        top, bottom = m.normals[-2], m.normals[-1]
        assert top[1] > 0.99 and bottom[1] < -0.99
        for n in m.normals[:-2]:
            assert abs(n[1]) < 1e-6


def test_near_plane_and_screen_clipping():
    r = T.Renderer(size=(640, 360))
    cam = T.Camera((0, 1, 0))
    r.begin(cam)
    r.add(T.grid_plane(40, 40, 4, 4, (90, 90, 90)), layer=0)
    for _, _, pts, _ in r._layers[0]:
        for x, y in pts:
            assert -40 <= x <= 680 and -40 <= y <= 400
    surf = pygame.Surface((640, 360))
    assert r.flush(surf) > 0


def test_sprites_lines_shadows_flush():
    r = _renderer()
    calls = []
    r.add_sprite((0, 0, 2), lambda s, x, y, ppu, d: calls.append((x, y, ppu, d)))
    r.add_line((-1, 0, 0), (1, 0, 0), (255, 0, 0))
    r.add_line((0, 0, -9), (0, 0, 3), (0, 255, 0))  # crosses the near plane
    r.add_shadow((0, -1, 0), 0.5)
    surf = pygame.Surface((640, 360))
    r.flush(surf)
    assert len(calls) == 1 and calls[0][2] > 0


def test_culling_skips_objects_behind_camera():
    r = _renderer()
    r.add(T.sphere(), pos=(0, 0, -20))
    r.add(T.sphere(), pos=(500, 0, 5))
    assert not r._layers.get(1)


def test_merge_and_transform_keep_faces():
    a = T.box().transformed(pos=(2, 0, 0), rot=(0.3, 0, 0), size=(1, 2, 1))
    b = T.pyramid().transformed(pos=(-2, 0, 0))
    m = T.merge(a, b)
    assert len(m.faces) == len(a.faces) + len(b.faces)
    assert len(m.verts) == len(a.verts) + len(b.verts)


def test_solid_meshes_sort_as_one_unit():
    from arcadium.gfx import three as T

    r = T.Renderer((320, 180))
    cam = T.Camera((0, 3, -6))
    cam.look_at((0, 0, 0))
    r.begin(cam)
    r.add(T.box(4, 1, 4, (200, 120, 80)), pos=(0, 0, 0), solid=True)
    keys = {item[0] for item in r._layers[1]}
    assert len(keys) == 1  # every visible face shares the object's depth
    r.begin(cam)
    r.add(T.box(4, 1, 4, (80, 120, 200)), pos=(1, 0, 0))
    assert len({item[0] for item in r._layers[1]}) > 1  # default: each face sorts on its own
